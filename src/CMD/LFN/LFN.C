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
        if ((byte)*p < 32 || (byte)*p == 127 || ((byte)*p >= 128 && !page) ||
            strchr("\\/:*?\"<>|", *p)) return 0;
    return p[-1] != '.' && p[-1] != ' ';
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
    if (!strcmp(base, "CON") || !strcmp(base, "NUL") ||
        !strcmp(base, "AUX") || !strcmp(base, "PRN") ||
        !strcmp(base, "CLOCK$") ||
        (n == 4 && isdigit(base[3]) &&
         (!strncmp(base,"LPT",3) || !strncmp(base,"COM",3)))) return DENIED;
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
            if (len > MAX_NAME) return BAD_PATH;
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
            rc = make_alias(p);
        }
        if (rc) return next && rc == NOT_FOUND ? BAD_PATH : rc;
        if (append(p->sfn, p->entry.alias, sizeof(p->sfn)) ||
            append(p->lfn, p->entry.name, sizeof(p->lfn))) return BAD_PATH;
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

static unsigned psp(void)
{
    union REGS r;
    r.h.ah = 0x62;
    intdos(&r, &r);
    return r.x.bx;
}

static int matches(const char *pat, const char *s)
{
    const char *star = NULL, *retry = NULL;
    if (!strcmp(pat, "*.*")) return 1;
    while (*s) {
        if (*pat == '*') { star = ++pat; retry = s; }
        else if (*pat == '?' || fold(*pat) == fold(*s)) {
            ++pat;
            ++s;
        } else if (star) { pat = star; s = ++retry; }
        else return 0;
    }
    while (*pat == '*') ++pat;
    return !*pat || !strcmp(pat, ".*");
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
        if (f->cx & 8) return UNSUPPORTED;
        rc = resolve(&from, PATTERN);
        if (rc) return rc;
        for (h = 0; h < SEARCHES && searches[h].owner; ++h) {}
        if (h == SEARCHES) return 4;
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
        rc = mount(q->drive);
        if (rc) return rc;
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
        return 0;
    }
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

static int add_name(struct path *p)
{
    int rc;
    if (!strcmp(p->leaf, p->entry.alias)) return 0;
    flush();
    rc = lookup(p->parent, p->entry.alias, &match);
    if (rc || strcmp(match.alias, p->entry.alias)) return IO_ERROR;
    rc = attach(p->parent, &match, p->leaf);
    if (rc == 112 && p->parent) {
        rc = extend_directory(p);
        if (!rc) rc = attach(p->parent, &match, p->leaf);
    }
    return rc;
}

static int open_file(struct frame far *f)
{
    union REGS r;
    int rc;
    unsigned action = f->dx;
    if (action & ~0x13 || (action & 3) == 3 || (f->bx & 7) > 2 ||
        (f->bx & 0x70) > 0x40) return 12;
    rc = resolve(&from, action & 16 ? CREATE : EXISTING);
    if (rc) return rc;
    if (from.exists && !(action & 3)) return 80;
    if (!from.exists) {
        /* No open SFT may refer to a directory slot while we place its
         * long name. Create exclusively, close, then reopen by alias. */
        r.x.ax = 0x5b00;
        r.x.cx = f->cx & 0x27;
        r.x.dx = (unsigned)from.sfn;
        intdos(&r, &r);
        if (r.x.cflag) return r.x.ax;
        r.x.bx = r.x.ax;
        r.h.ah = 0x3e;
        intdos(&r, &r);
        if (r.x.cflag) return r.x.ax;
        rc = add_name(&from);
        if (rc) {
            simple(0x4100, from.sfn, NULL, NULL);
            return rc;
        }
    }
    r.x.ax = 0x6c00;
    r.x.bx = f->bx & 0x70ff;
    r.x.cx = f->cx;
    r.x.dx = from.exists ? action & 3 : 1;
    r.x.si = (unsigned)from.sfn;
    intdos(&r, &r);
    if (r.x.cflag) return r.x.ax;
    f->ax = r.x.ax;
    f->cx = from.exists ? r.x.cx : 2;
    return 0;
}

static int rename_file(struct frame far *f)
{
    int rc;
    rc = resolve(&from, EXISTING);
    if (rc) return rc;
    rc = copy_in(MK_FP(f->es, f->di));
    if (!rc) rc = resolve(&to, CREATE);
    if (rc) return rc;
    if (*from.sfn != *to.sfn) return 17;
    if (to.exists || !*from.leaf) return DENIED;
    rc = simple(0x5600, from.sfn, to.sfn, NULL);
    if (rc) return rc;
    rc = add_name(&to);
    if (rc) {
        simple(0x5600, to.sfn, from.sfn, NULL);
        return rc;
    }
    flush();
    return detach(&from.entry);
}

unsigned __cdecl service(struct frame far *f)
{
    unsigned fn = f->ax & 255, attr = f->cx, drive;
    int rc;
    char *result;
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
        rc = resolve(&from, (f->cx & 255) == 1 ? EXISTING : CANONICAL);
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
        if (rc) simple(0x3a00, from.sfn, NULL, NULL);
        return rc;
    case 0x3b: return simple(0x3b00, from.sfn, NULL, NULL);
    case 0x41: case 0x3a:
        if (!*from.leaf) return DENIED;
        rc = simple(fn << 8, from.sfn, NULL, NULL);
        if (rc) return rc;
        flush();
        return detach(&from.entry);
    case 0x43:
        if ((f->bx & 255) > 1) return UNSUPPORTED;
        rc = simple(0x4300 | (f->bx & 255), from.sfn, NULL, &attr);
        f->cx = attr;
        return rc;
    }
    return UNSUPPORTED;
}

int main(void)
{
    union REGS r;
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
