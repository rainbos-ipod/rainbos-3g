/* The core's lists and Options on 2.3 (ticket 0261): "List Test" in Music after Audiobooks, a six-row list whose
 * last row opens a two-row list and whose other rows toggle a mark with redraw_row; and an option on every held row
 * of a music list, which opens the two-row list. RainbOS\listtest.txt keeps what happened, written whole after each
 * event. */

#include "rainbos.h"

extern void *apple_current_volume(void);
extern int apple_open(void *vol, const char *path, int mode);
extern int apple_write(int fd, const void *buf, unsigned len);
extern int apple_close(int fd);

#define MUSIC_MENU 0x25b9
#define AUDIOBOOKS 0x764

static const struct rainbos_api *rb;
static char trail[1024];
static unsigned trail_len;

static void note(const char *line)
{
    int fd;
    rb->log(line);
    while (*line && trail_len < sizeof trail - 1)
        trail[trail_len++] = *line++;
    if (trail_len < sizeof trail - 1)
        trail[trail_len++] = '\n';
    if ((fd = apple_open(apple_current_volume(), "RainbOS\\listtest.txt", 2)) >= 0) {
        apple_write(fd, trail, trail_len);
        apple_close(fd);
    }
}

static char marks[8];
static char buf[32];
static const char *const names[] = {"First", "Second", "Third", "Fourth", "Fifth", "Sixth"};

static const char *row_a(unsigned row)
{
    unsigned i = 0;
    for (const char *p = names[row]; *p; p++)
        buf[i++] = *p;
    if (marks[row]) {
        buf[i++] = ' ';
        buf[i++] = '*';
    }
    buf[i] = 0;
    return buf;
}

static const char *row_b(unsigned row) { return row == 0 ? "Inner one" : "Inner two"; }
static void closed_b(void) { note("listtest: inner closed"); }

static void choose_b(unsigned row)
{
    note(row ? "listtest: inner chose 1" : "listtest: inner chose 0");
    rb->close_list();
}

static struct rainbos_list inner = {0, 2, row_b, choose_b, closed_b};

static void choose_a(unsigned row)
{
    static char line[] = "listtest: marked 0";
    if (row == 5) {
        note(rb->open_list(&inner) ? "listtest: inner refused" : "listtest: inner opened");
        return;
    }
    marks[row] = !marks[row];
    line[sizeof line - 2] = (char)('0' + row);
    note(line);
    rb->redraw_row(row);
}

static void closed_a(void) { note("listtest: outer closed"); }
static struct rainbos_list outer = {0, 6, row_a, choose_a, closed_a};

static int open_fn(rainbos_u32 r, rainbos_u32 n, rainbos_u32 *a, rainbos_u32 *res)
{
    (void)r, (void)n, (void)a, (void)res;
    note(rb->open_list(&outer) ? "listtest: open refused" : "listtest: opened");
    return 1;
}


static const char *opt_text(rainbos_u32 m, int row)
{
    (void)m;
    return row >= -1 ? "Test Option" : 0;
}

static int opt_choose(rainbos_u32 m, int row)
{
    static char line[] = "listtest: option on row -1";
    char *at = line + sizeof line - 3;
    (void)m;
    if (row >= 0) {
        *at++ = (char)('0' + row % 10);
        *at = 0;
    }
    note(line);
    return rb->open_list(&inner);
}

static const struct rainbos_option opt = {opt_text, opt_choose};

void rainbos_init(const struct rainbos_api *api)
{
    unsigned fn, label;
    rb = api;
    fn = api->register_function(open_fn);
    label = api->register_string("List Test");
    outer.title = label;
    inner.title = api->register_string("Inner");
    if (api->add_menu_item(MUSIC_MENU, RAINBOS_TAG_ID(AUDIOBOOKS), RAINBOS_TAG_ID(fn), label))
        api->log("listtest: no menu item");
    if (api->add_option(10, &opt))
        api->log("listtest: no option");
    api->log("listtest: ready");
}
