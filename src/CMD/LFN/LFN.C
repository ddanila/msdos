/* Optional real-mode INT 21h/71h services for local FAT12 and FAT16. */
#include <dos.h>
#include <stdio.h>
#include <string.h>
#include <ctype.h>
#include "VFAT.H"

extern unsigned __cdecl install(void);
struct frame {
    unsigned ax, bx, cx, dx, si, di, bp, ds, es;
};

struct path {
    char sfn[128], lfn[MAX_PATH_LEN], leaf[256];
    unsigned parent, exists;
    struct item entry;
};
static struct path from, to;
static struct item match;
static char input[MAX_PATH_LEN], full[340];

static int copy_in(const char far *src)
{
    unsigned i;
    for (i = 0; i < sizeof(input); ++i) {
        char c = src[i];
        if (!c && !i) return BAD_PATH;
        input[i] = c == '/' ? '\\' : c;
        if (!c) return 0;
    }
    return BAD_PATH;
}

static unsigned default_drive(void)
{
    union REGS r;
    r.h.ah = 0x19;
    intdos(&r, &r);
    return r.h.al;
}

static int append(char *dst, const char *part, unsigned limit)
{
    unsigned n = strlen(dst);
    if (n + (n > 3) + strlen(part) >= limit) return BAD_PATH;
    if (n > 3) dst[n++] = '\\';
    strcpy(dst + n, part);
    return 0;
}

static int legal(const char *s)
{
    const char *p;
    if (!*s || strlen(s) > MAX_NAME) return 0;
    for (p = s; *p; ++p)
        if ((byte)*p < 32 || (byte)*p == 127 ||
            strchr("\\/:*?\"<>|", *p)) return 0;
    return p[-1] != '.' && p[-1] != ' ';
}

/* Without a conversion table only ASCII can be written as UTF-16. Existing
 * entries stay reachable by an alias with any OEM bytes. */
static int encodable(const char *s)
{
    if (!page)
        for (; *s; ++s)
            if ((byte)*s >= 128) return 0;
    return 1;
}

/* DOS takes a component for a character device by its name up to the first
 * dot, in any directory. A new file must not use the name of a port either,
 * whether or not its driver is loaded. */
static int device(const char *leaf, int create)
{
    char name[9];
    const byte far *dev;
    union REGS r;
    struct SREGS seg;
    unsigned i, links;
    memset(name, ' ', 8);
    for (i = 0; leaf[i] && leaf[i] != '.'; ++i) {
        if (i < 8) name[i] = toupper(leaf[i]);
        else if (leaf[i] != ' ') return 0;
    }
    if (*name == ' ') return 0;
    if (create && isdigit(name[3]) && !memcmp(name + 4, "    ", 4) &&
        (!memcmp(name, "COM", 3) || !memcmp(name, "LPT", 3))) return 1;
    segread(&seg);
    r.h.ah = 0x52;
    intdosx(&r, &r, &seg);
    dev = MK_FP(seg.es, r.x.bx + 0x22);
    for (links = 0; FP_OFF(dev) != 0xffff && links < 256; ++links) {
        if (dev[5] & 0x80) {
            for (i = 0; i < 8 && dev[10 + i] == (byte)name[i]; ++i) {}
            if (i == 8) return 1;
        }
        dev = *(const byte far * far *)dev;
    }
    return 0;
}

/* The last component of the path in input[]. */
static const char *last_part(void)
{
    const char *leaf = strrchr(input, '\\');
    return leaf ? leaf + 1 : input[1] == ':' ? input + 2 : input;
}

static int alias_char(char ch)
{
    return (byte)ch < 128 && (isalnum(ch) || strchr("$%'-_@~`!(){}^#&", ch) != NULL);
}

static int make_alias(struct path *p)
{
    const char *s = p->leaf, *dot = strrchr(s, '.');
    char base[9], ext[5], tail[8], *a = p->entry.alias;
    unsigned n = 0, e = 0, serial, prefix;
    int simple = 1, rc;
    if (device(s, 1)) return DENIED;
    while (*s && s != dot) {
        if (*s != '.' && *s != ' ' && n < 8) {
            if (!alias_char(*s)) simple = 0;
            base[n++] = alias_char(*s) ? toupper(*s) : '_';
        } else simple = 0;
        ++s;
    }
    if (!n) { base[n++] = '_'; simple = 0; }
    base[n] = 0;
    if (dot) {
        ext[e++] = '.';
        for (s = dot + 1; *s; ++s) {
            if (e == 4 || *s == ' ') { simple = 0; continue; }
            if (!alias_char(*s)) simple = 0;
            ext[e++] = alias_char(*s) ? toupper(*s) : '_';
        }
    }
    ext[e] = 0;
    if (simple) {
        strcpy(a, base);
        strcat(a, ext);
        return 0;
    }
    for (serial = 1; serial <= 9999; ++serial) {
        sprintf(tail, "~%u", serial);
        prefix = 8 - strlen(tail);
        if (prefix > n) prefix = n;
        memcpy(a, base, prefix);
        strcpy(a + prefix, tail);
        strcat(a, ext);
        rc = lookup(p->parent, a, &match);
        if (rc == NOT_FOUND) return 0;
        if (rc) return rc;
    }
    return DENIED;
}

/* DOS operations on a path through a JOIN act on another drive than the
 * one whose directory records we read. */
static int joined(struct path *p)
{
    static char real[128];
    union REGS r;
    struct SREGS seg;
    segread(&seg);
    seg.es = seg.ds;
    r.x.ax = 0x6000;
    r.x.si = (unsigned)p->sfn;
    r.x.di = (unsigned)real;
    intdosx(&r, &r, &seg);
    return !r.x.cflag && toupper(*real) != *p->sfn;
}

enum mode { EXISTING, CREATE, PATTERN, CANONICAL };
static int resolve(struct path *p, enum mode mode)
{
    union REGS r;
    unsigned drive, dir = 0, len;
    char *s = input, *end, *next;
    int rc;
    if (s[0] == '\\' && s[1] == '\\') return UNSUPPORTED;
    if (s[1] == ':') {
        drive = toupper((byte)*s) - 'A';
        s += 2;
    } else drive = default_drive();
    rc = mount(drive);
    if (rc) return rc;
    full[0] = 0;
    if (*s != '\\') {
        r.h.ah = 0x47;
        r.h.dl = drive + 1;
        r.x.si = (unsigned)full;
        intdos(&r, &r);
        if (r.x.cflag) return r.x.ax;
        if (*full && *s) strcat(full, "\\");
    }
    strcat(full, s);
    /* Collapse dot components before translating individual names. */
    s = end = full;
    while (*s) {
        while (*s == '\\') ++s;
        if (!*s) break;
        next = strchr(s, '\\');
        if (next) *next++ = 0;
        if (!strcmp(s, "..")) {
            while (end > full && end[-1] != '\\') --end;
            if (end > full) --end;
        } else if (strcmp(s, ".")) {
            len = strlen(s);
            /* DOS ignores trailing dots. In a pattern they are significant. */
            if (next || mode != PATTERN)
                while (len && (s[len - 1] == '.' || s[len - 1] == ' ')) --len;
            if (!len || len > MAX_NAME) return BAD_PATH;
            if (end != full) *end++ = '\\';
            memmove(end, s, len);
            end += len;
        }
        if (!next) break;
        s = next;
    }
    *end = 0;
    memset(p, 0, sizeof(*p));
    strcpy(p->sfn, "A:\\");
    p->sfn[0] += drive;
    strcpy(p->lfn, p->sfn);
    p->exists = 1;
    p->entry.raw[11] = 16;
    s = full;
    if (!*s && mode == PATTERN) return BAD_PATH;
    while (*s) {
        next = strchr(s, '\\');
        if (next) *next++ = 0;
        p->parent = dir;
        strcpy(p->leaf, s);
        if (!next && mode == PATTERN) return 0;
        if (!legal(s)) return BAD_PATH;
        rc = lookup(dir, s, &p->entry);
        if (rc == NOT_FOUND && !next && mode != EXISTING) {
            p->exists = 0;
            memset(&p->entry, 0, sizeof(p->entry));
            strcpy(p->entry.name, s);
            rc = encodable(s) ? make_alias(p) : BAD_PATH;
        }
        if (rc) return next && rc == NOT_FOUND ? BAD_PATH : rc;
        if (append(p->sfn, p->entry.alias, sizeof(p->sfn)) ||
            append(p->lfn, p->entry.name, sizeof(p->lfn))) return BAD_PATH;
        if (p->exists && (p->entry.raw[11] & 16) && joined(p)) return UNSUPPORTED;
        if (!next) break;
        if (!(p->entry.raw[11] & 16)) return BAD_PATH;
        dir = word(p->entry.raw + 26);
        if (!fat_volume_valid_cluster(&vol, dir)) return BAD_PATH;
        s = next;
    }
    return 0;
}

#define SEARCHES 8
struct search {
    unsigned owner, drive, mask, exhausted;
    struct cursor cur;
    char pattern[256];
};
static struct search searches[SEARCHES];
/* Set by the hook when the application has called DOS in between. */
static unsigned touched;
/* Drive number + 1 still mounted from the last search step, and its time. */
static unsigned warm, warm_tick;

static unsigned ticks(void)
{
    return *(volatile unsigned far *)MK_FP(0x40, 0x6c);
}

/* A process ended by Ctrl-C or a critical error does not pass the hook.
 * Its PSP no longer owns the memory block in front of it. */
static int live(unsigned owner)
{
    const byte far *block = MK_FP(owner - 1, 0);
    return *(const unsigned far *)MK_FP(owner, 0) == 0x20cd &&
        (*block == 'M' || *block == 'Z') &&
        *(const unsigned far *)(block + 1) == owner;
}

static unsigned psp(void)
{
    union REGS r;
    r.h.ah = 0x62;
    intdos(&r, &r);
    return r.x.bx;
}

/* As in DOS, '?' may match nothing before a dot or at the end, and a dot
 * before the wildcards of an extension matches a name without one. */
static int matches(const char *pat, const char *s)
{
    const char *star = NULL, *retry = NULL;
    int bare = !strchr(s, '.');
    if (!strcmp(pat, "*.*")) return 1;
    while (*s) {
        if (*pat == '*') { star = ++pat; retry = s; }
        else if (*pat == '?') {
            ++pat;
            if (*s != '.') ++s;
        } else if (fold(*pat) == fold(*s)) {
            ++pat;
            ++s;
        } else if (star) { pat = star; s = ++retry; }
        else return 0;
    }
    while (*pat == '*' || *pat == '?') ++pat;
    if (!*pat || !strcmp(pat, ".*")) return 1;
    if (*pat++ != '.' || !bare) return 0;
    while (*pat == '*' || *pat == '?') ++pat;
    return !*pat;
}

/* The DOS clock has no time zone. Use its wall time for FILETIME, with
 * the Gregorian day count measured from 1601-01-01. */
static void timestamp(byte *dst, unsigned date, unsigned time, unsigned format)
{
    static const unsigned start[] = {0,31,59,90,120,151,181,212,243,273,304,334};
    unsigned year = (date >> 9) + 1980, month = (date >> 5) & 15, day = date & 31;
    unsigned y = year - 1;
    DWORD days;
    unsigned __int64 ticks;
    if (!date) return;
    if (format) {
        memcpy(dst, &time, 2);
        memcpy(dst + 2, &date, 2);
        return;
    }
    if (!month || month > 12 || !day) return;
    days = 365UL * (y - 1600) + y / 4 - y / 100 + y / 400 - 388;
    days += start[month - 1] + day - 1;
    if (month > 2 && !(year % 4) && (year % 100 || !(year % 400))) ++days;
    ticks = days;
    ticks = (ticks * 86400UL + (time >> 11) * 3600UL +
             ((time >> 5) & 63) * 60 + (time & 31) * 2) * 10000000UL;
    memcpy(dst, &ticks, sizeof(ticks));
}

static int find(struct frame far *f, unsigned fn)
{
    unsigned h, owner = psp(), attr;
    struct search *q;
    byte data[318];
    int rc;
    if (fn != 0xa1 && f->si > 1) return UNSUPPORTED;
    if (fn == 0x4e) {
        /* Labels are not reported. Refuse only a search for nothing else. */
        if ((f->cx & 0x800) || (f->cx & 255) == 8) return UNSUPPORTED;
        rc = resolve(&from, PATTERN);
        if (rc) return rc;
        for (h = 0; h < SEARCHES && searches[h].owner; ++h) {}
        if (h == SEARCHES) {
            while (h)
                if (!live(searches[--h].owner)) searches[h].owner = 0;
            while (h < SEARCHES && searches[h].owner) ++h;
            if (h == SEARCHES) return 4;
        }
        q = &searches[h];
        q->drive = vol.drive;
        q->exhausted = 0;
        q->mask = f->cx;
        strcpy(q->pattern, from.leaf);
        begin(&q->cur, from.parent);
    } else {
        h = f->bx - 1;
        if (h >= SEARCHES || searches[h].owner != owner) return 6;
        q = &searches[h];
        if (fn == 0xa1) { q->owner = 0; return 0; }
        if (q->exhausted) return 18;
        /* Consecutive steps can share the volume and the cached sector. The
         * time limit is for media changes, which DOS cannot see either. */
        if (touched || warm != q->drive + 1 || ticks() - warm_tick > 18) {
            warm = 0;
            rc = mount(q->drive);
            if (rc) return rc;
        }
    }
    while (!(rc = next_item(&q->cur, &match))) {
        attr = match.raw[11];
        if ((attr & 0x16 & ~q->mask) ||
            (attr & (q->mask >> 8)) != (q->mask >> 8)) continue;
        if (!matches(q->pattern, match.name) && !matches(q->pattern, match.alias))
            continue;
        memset(data, 0, sizeof(data));
        data[0] = attr;
        timestamp(data + 4, word(match.raw + 16), word(match.raw + 14), f->si);
        timestamp(data + 12, word(match.raw + 18), 0, f->si);
        timestamp(data + 20, word(match.raw + 24), word(match.raw + 22), f->si);
        memcpy(data + 32, match.raw + 28, 4);
        strcpy((char *)data + 44, match.name);
        strcpy((char *)data + 304, match.alias);
        _fmemcpy(MK_FP(f->es, f->di), data, sizeof(data));
        f->ax = fn == 0x4e ? h + 1 : 0;
        f->cx = 0;
        q->owner = owner;
        warm = q->drive + 1;
        warm_tick = ticks();
        return 0;
    }
    warm = 0;
    q->exhausted = 1;
    return rc == 18 && fn == 0x4e ? NOT_FOUND : rc;
}

static int simple(unsigned ax, char *path, char *target, unsigned *attr)
{
    union REGS r;
    struct SREGS seg;
    segread(&seg);
    seg.es = seg.ds;
    r.x.ax = ax;
    r.x.cx = attr ? *attr : 0;
    r.x.dx = (unsigned)path;
    r.x.di = (unsigned)target;
    intdosx(&r, &r, &seg);
    if (r.x.cflag) return r.x.ax;
    if (attr) *attr = r.x.cx;
    return 0;
}

/* A VFAT chain may straddle a cluster boundary. Let DOS extend the
 * subdirectory by creating exclusive zero-length temporary entries. The
 * extension never edits a FAT or allocates a cluster itself. Bound the
 * work on heavily fragmented directories and clean up on every exit. */
static int extend_directory(struct path *p)
{
    char path[128], *tail;
    unsigned reserved[64], n = 0, holes = 0, trailing = 0, i, serial = 0;
    unsigned needed = (strlen(p->leaf) + 12) / 13 + 1;
    struct cursor cur;
    struct place pos;
    union REGS r;
    int rc;
    begin(&cur, p->parent);
    while (!(rc = next_slot(&cur, &pos))) {
        if (sector[pos.off] && sector[pos.off] != 0xe5) trailing = 0;
        else {
            if (++holes >= 64) return 112;
            ++trailing;
        }
    }
    if (rc != 18) return rc;
    /* Include the first slot of each additional cluster. */
    i = holes + 1;
    while (trailing + RECORDS * vol.sectors_per_cluster < needed) {
        trailing += RECORDS * vol.sectors_per_cluster;
        i += RECORDS * vol.sectors_per_cluster;
    }
    if (i > 64) return 112;
    strcpy(path, p->sfn);
    tail = strrchr(path, '\\') + 1;
    if (tail - path > sizeof(path) - 13) return BAD_PATH;
    rc = 0;
    while (n < i) {
        if (++serial > 9999) { rc = 112; break; }
        sprintf(tail, "_LFN%04u.TMP", serial);
        r.x.ax = 0x5b00;
        r.x.cx = 0;
        r.x.dx = (unsigned)path;
        intdos(&r, &r);
        if (r.x.cflag) {
            if (r.x.ax == 80) continue;
            rc = r.x.ax;
            break;
        }
        reserved[n++] = serial;
        r.x.bx = r.x.ax;
        r.h.ah = 0x3e;
        intdos(&r, &r);
        if (r.x.cflag) { rc = r.x.ax; break; }
    }
    while (n) {
        sprintf(tail, "_LFN%04u.TMP", reserved[--n]);
        if (simple(0x4100, path, NULL, NULL)) rc = IO_ERROR;
    }
    flush();
    return rc;
}

/* Give a file that DOS has created or renamed its long name. A file without
 * one can still show another: slots left by a write error, or the old name of
 * this file, fit when the checksum happens to be the same. Remove them. */
static int add_name(struct path *p)
{
    int rc;
    flush();
    rc = lookup(p->parent, p->entry.alias, &match);
    if (rc || strcmp(match.alias, p->entry.alias)) return IO_ERROR;
    if (!strcmp(p->leaf, p->entry.alias)) return match.count ? detach(&match) : 0;
    rc = attach(p->parent, &match, p->leaf);
    if (rc == 112 && p->parent) {
        rc = extend_directory(p);
        if (!rc) rc = attach(p->parent, &match, p->leaf);
    }
    return rc;
}

/* Make sure that add_name will find room, before DOS renames the file. */
static int reserve(struct path *p, const struct item *own)
{
    struct place slots[SLOTS + 1];
    int rc;
    if (!strcmp(p->leaf, p->entry.alias)) return 0;
    rc = find_run(p->parent, (strlen(p->leaf) + 12) / 13,
                  own ? &own->slots[own->count] : NULL, slots);
    return rc == 112 && p->parent ? extend_directory(p) : rc;
}

/* Remove a new file or directory, with a name already attached to it. */
static void discard(struct path *p, unsigned fn)
{
    int rc;
    flush();
    rc = lookup(p->parent, p->entry.alias, &match);
    if (simple(fn, p->sfn, NULL, NULL)) return;
    flush();
    if (!rc && !strcmp(match.alias, p->entry.alias)) detach(&match);
}

/* DOS writes the attributes in the SFT to the directory on close, so a new
 * file gets its read-only bit there. Clear the "clean" flag as well: then
 * the entry is updated even if the application writes nothing. */
static void set_readonly(unsigned handle)
{
    union REGS r;
    struct SREGS seg;
    byte far *p;
    segread(&seg);
    r.x.ax = 0x1220;
    r.x.bx = handle;
    int86x(0x2f, &r, &r, &seg);
    if (r.x.cflag) return;
    r.x.bx = *(byte far *)MK_FP(seg.es, r.x.di);
    r.x.ax = 0x1216;
    int86x(0x2f, &r, &r, &seg);
    if (r.x.cflag) return;
    p = MK_FP(seg.es, r.x.di);
    p[4] |= 1;
    p[5] &= ~0x40;
}

static int open_dos(struct frame far *f, const char *path, unsigned action)
{
    union REGS r;
    r.x.ax = 0x6c00;
    r.x.bx = f->bx & 0x70ff;
    r.x.cx = f->cx;
    r.x.dx = action;
    r.x.si = (unsigned)path;
    intdos(&r, &r);
    if (r.x.cflag) return r.x.ax;
    f->ax = r.x.ax;
    f->cx = r.x.cx;
    return 0;
}

static int open_file(struct frame far *f)
{
    union REGS r;
    int rc;
    unsigned action = f->dx, attr = f->cx;
    const char *leaf;
    if (action & ~0x13 || (action & 3) == 3 || (f->bx & 7) > 2 ||
        (f->bx & 0x70) > 0x40) return 12;
    leaf = last_part();
    if (device(leaf, 0)) return open_dos(f, leaf, action);
    rc = resolve(&from, action & 16 ? CREATE : EXISTING);
    if (rc) return rc;
    if (from.exists && !(action & 3)) return 80;
    if (!from.exists) {
        /* No open SFT may refer to a directory slot while we place its
         * long name. Create exclusively, close, then reopen by alias. */
        r.x.ax = 0x5b00;
        r.x.cx = attr & 0x26;     /* read-only would refuse the reopen */
        r.x.dx = (unsigned)from.sfn;
        intdos(&r, &r);
        if (r.x.cflag) return r.x.ax;
        r.x.bx = r.x.ax;
        r.h.ah = 0x3e;
        intdos(&r, &r);
        rc = r.x.cflag ? r.x.ax : add_name(&from);
        if (!rc) rc = open_dos(f, from.sfn, 1);
        if (rc) {
            discard(&from, 0x4100);
            return rc;
        }
        if (attr & 1) set_readonly(f->ax);
        f->cx = 2;
        return 0;
    }
    return open_dos(f, from.sfn, action & 3);
}

/* After a failed move DOS may have put the short entry back in another
 * slot, away from its long name. Write the name again next to it. */
static void restore_name(void)
{
    int rc;
    flush();
    if (lookup(from.parent, from.entry.alias, &match) ||
        strcmp(match.alias, from.entry.alias) ||
        match.count == from.entry.count ||
        !strcmp(from.entry.name, from.entry.alias)) return;
    rc = attach(from.parent, &match, from.entry.name);
    if (!rc) detach(&from.entry);
    /* In a full directory only the slots of the old name have room for it. */
    else if (rc == 112 && !detach(&from.entry))
        attach(from.parent, &match, from.entry.name);
}

/* The name in an SFT, compared as DOS does on close. It differs if the file
 * was deleted or the disk changed since, and another file has the entry. */
static int same_file(const byte far *name, const byte *raw)
{
    unsigned i;
    for (i = 0; i < 11; ++i)
        if (name[i] != raw[i] && (i || name[0] != 0xe5 || raw[0] != 5)) return 0;
    return 1;
}

/* DOS finds the directory entry of an open file by its position (see
 * src/INC/SF.INC). Search the tables for handles and for FCBs. */
static int is_open(const struct item *it)
{
    union REGS r;
    struct SREGS seg;
    const byte far *lists, far *table, far *file;
    const struct place *at = &it->slots[it->count];
    unsigned i, n, links;
    segread(&seg);
    r.h.ah = 0x52;
    intdosx(&r, &r, &seg);
    lists = MK_FP(seg.es, r.x.bx);
    for (i = 4; i <= 0x1a; i += 0x1a - 4) {
        table = *(const byte far * far *)(lists + i);
        for (links = 0; table && FP_OFF(table) != 0xffff && links < 256; ++links) {
            file = table + 6;
            for (n = *(const unsigned far *)(table + 4); n--; file += 59)
                if (*(const unsigned far *)file &&
                    !(*(const unsigned far *)(file + 5) & 0x8080) &&
                    (file[5] & 0x3f) == vol.drive &&
                    *(const DWORD far *)(file + 0x1b) == at->block &&
                    file[0x1f] == at->off / 32 &&
                    same_file(file + 0x20, it->raw)) return 1;
            table = *(const byte far * far *)table;
        }
    }
    return 0;
}

static int rename_file(struct frame far *f)
{
    int rc, own;
    rc = resolve(&from, EXISTING);
    if (rc) return rc;
    rc = copy_in(MK_FP(f->es, f->di));
    if (!rc) rc = resolve(&to, CREATE);
    if (rc) return rc;
    if (*from.sfn != *to.sfn) return 17;
    if (!*from.leaf || !*to.leaf) return DENIED;
    /* The new name can lead to the file itself: another letter case, or
     * its alias. Then only the long name changes. */
    own = to.exists && to.parent == from.parent &&
        same(to.entry.slots[to.entry.count], from.entry.slots[from.entry.count]);
    if (to.exists && !own) return DENIED;
    if (own && strcmp(to.leaf, to.entry.alias) && !encodable(to.leaf)) return BAD_PATH;
    /* The entry moves, and closing the file would not find it any more. */
    if (is_open(&from.entry)) return SHARING;
    rc = reserve(&to, to.parent == from.parent ? &from.entry : NULL);
    if (rc) return rc;
    if (!own) {
        rc = simple(0x5600, from.sfn, to.sfn, NULL);
        if (rc) return rc;
    }
    rc = add_name(&to);
    if (rc) {
        if (!own) {
            simple(0x5600, to.sfn, from.sfn, NULL);
            restore_name();
        }
        return rc;
    }
    /* The file has its new name. An error here leaves only unused slots. */
    flush();
    detach(&from.entry);
    return 0;
}

/* Actions 3 to 8 of 7143h: set (odd) or get (even) the time and date of the
 * last write, the date of the last access, and the time and date of creation
 * with the units of 10 ms that DOS times lack. */
static int dates(struct frame far *f, unsigned action)
{
    byte *r = from.entry.raw;
    if (action < 3 || action > 8) return UNSUPPORTED;
    if (!*from.leaf) return DENIED;             /* the root has no entry */
    if (action & 1) {
        /* Closing the file could write the old date back. */
        if (is_open(&from.entry)) return SHARING;
        used = 0;
        r = edit(from.entry.slots[from.entry.count]);
        if (!r || memcmp(r, from.entry.raw, 32)) return IO_ERROR;
    }
    switch (action) {
    case 3: put(r + 22, f->cx); put(r + 24, f->di); break;
    case 4: f->cx = word(r + 22); f->di = word(r + 24); break;
    case 5: put(r + 18, f->di); break;
    case 6: f->di = word(r + 18); break;
    case 7: r[13] = f->si; put(r + 14, f->cx); put(r + 16, f->di); break;
    case 8: f->si = r[13]; f->cx = word(r + 14); f->di = word(r + 16); break;
    }
    return action & 1 ? commit_records() : 0;
}

unsigned __cdecl service(struct frame far *f, unsigned called)
{
    unsigned fn = f->ax & 255, attr = f->cx, drive;
    int rc;
    char *result;
    touched = called;
    if (f->ax != 0x714f) warm = 0;
    if ((f->ax >> 8) != 0x71) {
        unsigned i, owner = psp();
        for (i = 0; i < SEARCHES; ++i)
            if (searches[i].owner == owner) searches[i].owner = 0;
        return 0;
    }
    if (fn == 0xff && f->bx == 0x4c46) { f->ax = 0x4e31; return 0; }
    if (fn == 0x4f || fn == 0xa1) return find(f, fn);
    if (fn == 0x47) {
        drive = f->dx & 255;
        input[0] = 'A' + (drive ? drive - 1 : default_drive());
        strcpy(input + 1, ":.");
    } else {
        switch (fn) {
        case 0x39: case 0x3a: case 0x3b: case 0x41: case 0x43:
        case 0x4e: case 0x56: case 0x60: case 0x6c: case 0xa0: break;
        default: return UNSUPPORTED;
        }
        rc = copy_in(MK_FP(f->ds, (fn == 0x60 || fn == 0x6c) ? f->si : f->dx));
        if (rc) return rc;
    }
    switch (fn) {
    case 0xa0:
        rc = mount(input[1] == ':' ? toupper((byte)input[0]) - 'A' : default_drive());
        if (rc) return rc;
        if (f->cx >= 4) _fmemcpy(MK_FP(f->es, f->di), "FAT", 4);
        f->bx = 0x4002;
        f->cx = MAX_NAME;
        f->dx = MAX_PATH_LEN;
        return 0;
    case 0x4e: return find(f, fn);
    case 0x6c: return open_file(f);
    case 0x56: return rename_file(f);
    case 0x60:
        if ((f->cx & 255) > 2) return UNSUPPORTED;
        /* The caller falls back to function 60h, which knows devices. */
        if (device(last_part(), 0)) return UNSUPPORTED;
        rc = resolve(&from, (f->cx & 255) == 1 ? EXISTING : CANONICAL);
        if (rc == DENIED && device(last_part(), 1)) rc = UNSUPPORTED;
        if (rc) return rc;
        result = (f->cx & 255) == 1 ? from.sfn : from.lfn;
        _fmemcpy(MK_FP(f->es, f->di), result, strlen(result) + 1);
        return 0;
    case 0x47:
        rc = resolve(&from, EXISTING);
        if (rc) return rc;
        _fmemcpy(MK_FP(f->ds, f->si), from.lfn + 3, strlen(from.lfn + 3) + 1);
        return 0;
    }
    rc = resolve(&from, fn == 0x39 ? CREATE : EXISTING);
    if (rc) return rc;
    switch (fn) {
    case 0x39:
        if (from.exists) return DENIED;
        rc = simple(0x3900, from.sfn, NULL, NULL);
        if (rc) return rc;
        rc = add_name(&from);
        if (rc) discard(&from, 0x3a00);
        return rc;
    case 0x3b: return simple(0x3b00, from.sfn, NULL, NULL);
    case 0x41: case 0x3a:
        if (!*from.leaf) return DENIED;
        rc = simple(fn << 8, from.sfn, NULL, NULL);
        if (rc) return rc;
        flush();
        detach(&from.entry);
        return 0;
    case 0x43:
        if ((f->bx & 255) > 1) return dates(f, f->bx & 255);
        rc = simple(0x4300 | (f->bx & 255), from.sfn, NULL, &attr);
        f->cx = attr;
        return rc;
    }
    return UNSUPPORTED;
}

int main(int argc, char **argv)
{
    union REGS r;
    (void)argv;
    if (argc > 1) {
        puts("Adds long filename services (INT 21h/71h) for FAT12 and FAT16 drives.\n\n"
             "LFN\n\n"
             "Stays resident until the computer restarts. Experimental: back up your\n"
             "disks.");
        return 0;
    }
    r.x.ax = 0x71ff;
    r.x.bx = 0x4c46;
    intdos(&r, &r);
    if (r.x.ax == 0x4e31) {
        puts("LFN already installed");
        return 1;
    }
    puts("Installing FAT long filename services");
    {
        unsigned env = *(unsigned far *)MK_FP(psp(), 0x2c);
        if (env) _dos_freemem(env);
        r.x.dx = install();
        r.x.ax = 0x3100;
        intdos(&r, &r);
    }
    return 0;
}
