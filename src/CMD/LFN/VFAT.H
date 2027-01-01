/* Local FAT12/16 directory streams. Keep DOS in charge of data clusters,
 * sharing, file handles and directory creation. */
#include "../RECOVERY/FATVOL.H"
typedef unsigned char byte;
typedef unsigned long DWORD;
extern unsigned __cdecl abs_read(unsigned, DWORD, unsigned, void *);
extern unsigned __cdecl abs_write(unsigned, DWORD, unsigned, void *);

#define UNSUPPORTED 0x7100
#define IO_ERROR 29
#define NOT_FOUND 2
#define BAD_PATH 3
#define DENIED 5
#define SHARING 32
#define MAX_NAME 255
#define MAX_PATH_LEN 260
#define SLOTS 20
#define RECORDS 16

static const struct codepage {
    unsigned id, unicode[128];
    byte upper[128];
} pages[] = {
#include "OEM.INC"
};
static const struct codepage *page;

static void select_page(void)
{
    union REGS r;
    unsigned i;
    r.x.ax = 0x6601;
    intdos(&r, &r);
    page = NULL;
    for (i = 0; i < sizeof(pages) / sizeof(pages[0]); ++i)
        if (!r.x.cflag && pages[i].id == r.x.bx) page = &pages[i];
}

static byte oem(unsigned ch)
{
    unsigned i;
    if (ch < 128) return ch;
    if (page)
        for (i = 0; i < 128; ++i)
            if (page->unicode[i] == ch) return i + 128;
    return 0;
}

static byte fold(byte ch)
{
    if (ch < 128) return toupper(ch);
    return page ? page->upper[ch - 128] : ch;
}

static int equal(const char *a, const char *b)
{
    while (*a && fold(*a) == fold(*b)) { ++a; ++b; }
    return *a == *b;
}

static struct fat_volume vol;
static byte sector[512], fatbuf[1024];
static DWORD cached;
static const byte offsets[13] = {1,3,5,7,9,14,16,18,20,22,24,28,30};

static unsigned word(const byte *p)
{
    return p[0] | ((unsigned)p[1] << 8);
}

static void put(byte *p, unsigned value)
{
    p[0] = value;
    p[1] = value >> 8;
}

static void flush(void)
{
    union REGS r;
    r.h.ah = 0x0d;
    intdos(&r, &r);
    cached = 0;
}

static int mount(unsigned drive)
{
    DWORD bytes;
    byte dpb[19];
    struct SREGS seg;
    union REGS r;
    select_page();
    if (drive >= 26) return 15;
    r.x.ax = 0x4409;
    r.x.bx = drive + 1;
    intdos(&r, &r);
    if (r.x.cflag || (r.x.dx & 0x9000)) return UNSUPPORTED;
    /* Match the live DOS layout (src/INC/DPB.INC) before accessing
     * media. A substituted drive or a differently interpreted BPB must
     * never combine DOS file operations with another directory view. */
    segread(&seg);
    r.h.ah = 0x32;
    r.h.dl = drive + 1;
    intdosx(&r, &r, &seg);
    if (r.h.al) return UNSUPPORTED;
    _fmemcpy(dpb, MK_FP(seg.ds, r.x.bx), sizeof(dpb));
    if (dpb[0] != drive || word(dpb + 2) != 512) return UNSUPPORTED;
    flush();
    if (fat_volume_open(&vol, drive, sector) != FATVOL_OK ||
        vol.root_entries > 2032 || vol.root_entries % RECORDS ||
        vol.sectors_per_cluster != dpb[4] + 1 ||
        vol.reserved_sectors != word(dpb + 6) ||
        vol.fat_count != dpb[8] || vol.root_entries != word(dpb + 9) ||
        vol.data_start != word(dpb + 11) || vol.clusters + 1 != word(dpb + 13) ||
        vol.sectors_per_fat != word(dpb + 15) ||
        vol.root_start != word(dpb + 17))
        return UNSUPPORTED;
    bytes = (vol.clusters + 2UL) * (vol.fat16 ? 2 : 3);
    if (!vol.fat16) bytes = (bytes + 1) / 2;
    if (bytes > vol.sectors_per_fat * 512UL) return UNSUPPORTED;
    /* Without a geometry fat_volume_get uses INT 25h. Its raw INT 13h path
     * takes the DOS drive for a BIOS unit, which is wrong for the logical
     * B: of a single-floppy machine. */
    vol.sectors_per_track = 0;
    return 0;
}

struct cursor {
    unsigned cluster, block, index, hops;
};
struct place { DWORD block; unsigned off; };
struct item {
    char name[261], alias[14];
    byte raw[32];
    unsigned count;
    struct place slots[SLOTS + 1];
};

static void begin(struct cursor *c, unsigned cluster)
{
    memset(c, 0, sizeof(*c));
    c->cluster = cluster;
}

static int load(DWORD block)
{
    if (block < vol.root_start || block >= vol.total_sectors) return IO_ERROR;
    if (block != cached) {
        cached = 0;
        if (abs_read(vol.drive, block, 1, sector)) return IO_ERROR;
        cached = block;
    }
    return 0;
}

/* Return 18 only for a normal end of directory. */
static int next_slot(struct cursor *c, struct place *p)
{
    unsigned next;
    if (c->index == RECORDS) {
        ++c->block;
        c->index = 0;
    }
    if (!c->cluster) {
        if (c->block >= vol.root_sectors) return 18;
        p->block = vol.root_start + c->block;
    } else {
        if (c->block == vol.sectors_per_cluster) {
            if (++c->hops > vol.clusters ||
                fat_volume_get(&vol, c->cluster, &next, fatbuf)) return IO_ERROR;
            if (fat_volume_eoc(&vol, next)) return 18;
            if (!fat_volume_valid_cluster(&vol, next) ||
                next >= (vol.fat16 ? 0xfff0U : 0xff0U)) return IO_ERROR;
            c->cluster = next;
            c->block = 0;
        }
        if (!fat_volume_valid_cluster(&vol, c->cluster)) return IO_ERROR;
        p->block = fat_volume_cluster_sector(&vol, c->cluster) + c->block;
    }
    p->off = 32 * c->index++;
    return load(p->block);
}

static byte checksum(const byte *raw)
{
    byte n = 0;
    unsigned i;
    for (i = 0; i < 11; ++i)
        n = ((n >> 1) | (n << 7)) + raw[i];
    return n;
}

static void unpack(char *name, const byte *r)
{
    unsigned i;
    for (i = 0; i < 8 && r[i] != ' '; ++i) *name++ = r[i];
    if (r[8] != ' ') {
        *name++ = '.';
        for (i = 8; i < 11 && r[i] != ' '; ++i) *name++ = r[i];
    }
    *name = 0;
}

/* Never pass a separator, wildcard or embedded NUL from untrusted
 * directory bytes to a conventional DOS path operation. */
static int safe_alias(const byte *raw)
{
    unsigned i;
    int pad = 0;
    if (*raw == '.') return !memcmp(raw, ".          ", 11) ||
                            !memcmp(raw, "..         ", 11);
    if (*raw == ' ') return 0;
    for (i = 0; i < 11; ++i) {
        if (i == 8) pad = 0;
        if (raw[i] == ' ') pad = 1;
        else if (pad || (raw[i] < 32 && (i || raw[i] != 5)) ||
                 strchr("\\/:*?\"<>|.+,;=[]", raw[i])) return 0;
    }
    return 1;
}

/* Accept only complete, correctly ordered UTF-16 chains tied to the
 * following alias. A name outside the code page is shown by its alias but
 * keeps its slots, so that deleting or renaming the file removes them. */
static int next_item(struct cursor *c, struct item *it)
{
    struct place p;
    unsigned left = 0, count = 0, sum = 0, i, ch, idx;
    int rc, shown = 0, padding;
    byte *r;
    while (!(rc = next_slot(c, &p))) {
        r = sector + p.off;
        if (!*r) return 18;
        if (*r == 0xe5) { count = 0; continue; }
        if (r[11] == 15) {
            if (*r & 0x40) {
                count = left = *r ^ 0x40;
                if (!count || count > SLOTS) { count = 0; continue; }
                sum = r[13];
                it->name[count * 13] = 0;
                shown = 1;
            }
            if (!count || !left || (*r & ~0x40) != left ||
                r[12] || r[13] != sum || word(r + 26)) {
                count = 0;
                continue;
            }
            it->slots[count - left] = p;
            padding = 0;
            for (i = 0; i < 13; ++i) {
                idx = (left - 1) * 13 + i;
                ch = word(r + offsets[i]);
                if (padding) {
                    if (ch != 0xffff) shown = 0;
                } else if (!ch && left == count && i) {
                    padding = 1;
                    it->name[idx] = 0;
                } else {
                    ch = oem(ch);
                    if (ch < 32 || ch == 127 || idx >= MAX_NAME ||
                        strchr("\\/:*?\"<>|", ch)) shown = 0;
                    it->name[idx] = (char)ch;
                }
            }
            --left;
            continue;
        }
        if ((r[11] & 8) || !safe_alias(r)) { count = 0; continue; }
        memcpy(it->raw, r, 32);
        unpack(it->alias, r);
        if (*it->alias == 5) *it->alias = (char)0xe5;
        if (!count || left || checksum(r) != sum || *r == '.')
            count = shown = 0;
        if (!shown) strcpy(it->name, it->alias);
        it->slots[count] = p;
        it->count = count;
        return 0;
    }
    return rc;
}

static int lookup(unsigned dir, const char *name, struct item *it)
{
    struct cursor cur;
    int rc;
    begin(&cur, dir);
    while (!(rc = next_item(&cur, it))) {
        if (equal(name, it->alias) || equal(name, it->name)) return 0;
    }
    return rc == 18 ? NOT_FOUND : rc;
}

/* A complete name needs at most 21 records (three sectors), and the old
 * short entry can be in a fourth. Stage and verify all changes before
 * writing, retaining the original sectors for I/O error rollback. Sectors
 * are written in the order in which they were first edited. */
struct change {
    DWORD block;
    byte before[512], after[512];
};
static struct change changes[6];
static unsigned used;

static byte *edit(struct place p)
{
    struct change *s;
    unsigned i;
    for (i = 0; i < used; ++i)
        if (changes[i].block == p.block) return changes[i].after + p.off;
    if (used == 6 || load(p.block)) return NULL;
    s = &changes[used++];
    s->block = p.block;
    memcpy(s->before, sector, 512);
    memcpy(s->after, sector, 512);
    return s->after + p.off;
}

static int commit_records(void)
{
    struct change *s;
    unsigned i;
    cached = 0;
    for (i = 0; i < used; ++i) {
        s = &changes[i];
        if (abs_read(vol.drive, s->block, 1, sector) ||
            memcmp(sector, s->before, 512)) return IO_ERROR;
    }
    for (i = 0; i < used; ++i) {
        s = &changes[i];
        if (abs_write(vol.drive, s->block, 1, s->after)) {
            /* Undo in reverse, so that the short entry never disappears.
             * The failed sector itself may have been written in part. */
            for (++i; i--;)
                abs_write(vol.drive, changes[i].block, 1, changes[i].before);
            return IO_ERROR;
        }
    }
    return 0;
}

static void encode(byte *r, const char *name, unsigned n, unsigned count, byte sum)
{
    unsigned i, index, length = strlen(name), ch;
    memset(r, 0, 32);
    r[0] = n | (n == count ? 0x40 : 0);
    r[11] = 15;
    r[13] = sum;
    for (i = 0; i < 13; ++i) {
        index = (n - 1) * 13 + i;
        ch = index > length ? 0xffff : (byte)name[index];
        if (ch >= 128 && ch != 0xffff) ch = page->unicode[ch - 128];
        put(r + offsets[i], ch);
    }
}

static int same(struct place a, struct place b)
{
    return a.block == b.block && a.off == b.off;
}

/* Find consecutive free slots for a name of `count` records and its short
 * entry. The slot of that entry counts as free, because it moves. */
static int find_run(unsigned dir, unsigned count, const struct place *own,
                    struct place *slots)
{
    struct cursor cur;
    struct place p;
    unsigned run = 0;
    byte *r;
    int rc;
    begin(&cur, dir);
    while (!(rc = next_slot(&cur, &p))) {
        r = sector + p.off;
        if (*r && *r != 0xe5 && !(own && same(p, *own))) {
            run = 0;
            continue;
        }
        slots[run++] = p;
        if (run == count + 1) return 0;
    }
    return rc == 18 ? 112 : rc;
}

/* The short entry has already been created or renamed and closed by DOS.
 * Never overwrite another live record, including an unrecognized LFN.
 * Edit the new short entry first and the old one last. If the power fails
 * between two sectors, the file then has two entries instead of none. */
static int attach(unsigned dir, struct item *it, const char *name)
{
    unsigned count = (strlen(name) + 12) / 13, i;
    struct place slots[SLOTS + 1], original = it->slots[it->count];
    byte *r;
    int rc, moved = 1;
    used = 0;
    if (!count) return 0;
    rc = find_run(dir, count, &original, slots);
    if (rc) return rc;
    for (i = count + 1; i--;) {
        r = edit(slots[i]);
        if (!r) return IO_ERROR;
        if (same(slots[i], original)) {
            if (memcmp(r, it->raw, 32)) return IO_ERROR;
            moved = 0;
        } else if (*r && *r != 0xe5) return IO_ERROR;
        if (i == count) memcpy(r, it->raw, 32);
        else encode(r, name, count - i, count, checksum(it->raw));
    }
    if (moved) {
        r = edit(original);
        if (!r || memcmp(r, it->raw, 32)) return IO_ERROR;
        *r = 0xe5;
    }
    return commit_records();
}

/* Only remove records previously validated against this exact alias. */
static int detach(struct item *it)
{
    unsigned i;
    byte *r;
    used = 0;
    for (i = 0; i < it->count; ++i) {
        r = edit(it->slots[i]);
        if (!r || r[11] != 15 || r[13] != checksum(it->raw) ||
            r[0] != ((it->count - i) | (i ? 0 : 0x40))) return IO_ERROR;
        *r = 0xe5;
    }
    return commit_records();
}
