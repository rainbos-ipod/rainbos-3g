/* RainbOS 3G core, ticket 0247: the RainbOS 4G core's safe start, extension loader, strings and menu items, heap
 * report and crash screen on Apple's RetailOS 2.3 for the iPod 3G, a PP5002. Its addresses are in
 * docs/research/3g-core-address-map.md; what differs from the 4G's core is in core/README.md. */

#include "rainbos.h"
#include "list.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define REG32(a) (*(volatile u32 *)(a))

/* Apple's file layer, bound in apple.ld. Paths are volume-relative, with backslashes and no leading separator. */
extern void *apple_current_volume(void);
extern int apple_open(void *vol, const char *path, int mode);
extern int apple_read(int fd, void *buf, u32 len);
extern int apple_write(int fd, const void *buf, u32 len);
extern int apple_close(int fd);
extern int apple_opendir(void *vol, const char *path, int a, int b, int c);
extern int apple_readdir(int dir, char *buf, u32 chars);
extern int apple_closedir(int dir);
extern void *apple_alloc(u32 bytes, int how);
extern void apple_free(void *block);
extern u32 *apple_new_function(u32 parent, rainbos_function entry, u32 nargs, u32 flags, u32 scope, u32 tagged_id);
extern u32 apple_resource(u32 type, int id);

/* crash.c */
extern void crash_boot(void (*log)(const char *));
extern void crash_poll(void);
extern void crash_loaded(u32 base, u32 bytes, const char *file, u32 file_bytes, u32 file_sum);
extern int crash_skipped(const char *file, u32 bytes, u32 sum);
extern u32 crash_sum(const void *data, u32 bytes, u32 sum);
#define CRASH_SUM_START 2166136261u

/* hooks.S */
extern void core_sync_code(void);
extern const u32 ext_trampoline[], ext_trampoline_end[], ext_trampoline_displaced[], ext_trampoline_return[],
    ext_trampoline_handler[];

#define OPEN_READ 1
#define OPEN_WRITE 2

/* Apple's allocator's control block, as 2.3's heap set-up 0xe72e4 and 0xe83a0 load it from 0x380500, in 3.1.1's
 * order: free bytes at +4, used bytes at +8 and allocations at +0xc (I: the base aligns with 3.1.1's, the field
 * order is not checked). 2.3's region table and free list are not found, so the report leaves out the walk of the
 * free list that the 4G's gives. */
#define HEAP_FREE 0x380504
#define HEAP_USED 0x380508
#define HEAP_ALLOCS 0x38050c

/* GPIO A's input, which Apple's button tasks read through 0x9eec0 (V): Next 0x01, Select 0x02, Play 0x04, Previous
 * 0x08, Menu 0x10 and the hold switch 0x20, all active low (R, Rockbox). Hold on pulls every button low too. The
 * pins are levels, so a button held since the reset reads as held, which the 4G's click wheel does not give. */
#define GPIOA_INPUT 0xcf000030
#define BUTTON_SELECT 0x02
#define BUTTON_MENU 0x10
#define BUTTON_HOLD 0x20
#define BUTTONS_ALL 0x1f
/* Menu and Select: Menu and Play resets a 3G, and Previous and Next start disk mode, so this collides with neither. */
#define SAFE_BOOT_COMBO (BUTTON_MENU | BUTTON_SELECT)

#define USEC_TIMER 0xcf001110
/* GPIO C4 is low on FireWire power (R, Rockbox; rainbow-emu models it so). How a 3G on its dock's USB shows is not
 * known. */
#define GPIOC_INPUT 0xcf000038
#define GPIOC_FIREWIRE 0x10
/* The I2S controller's configuration, bit 0 its enable (R, Rockbox's IIS_ENABLE). */
#define IIS_CONFIG 0xc0002500
#define IIS_ENABLE 0x01

static const char HELLO_PATH[] = "RainbOS\\hello.txt";
static const char REPORT_PATH[] = "RainbOS\\heap.txt";
static const char EXT_DIR[] = "RainbOS\\ext";
static const char LOAD_PATH[] = "RainbOS\\load.txt";
/* Each boot rewrites heap.txt and load.txt, so before it does, the logs of earlier boots move along a chain:
 * heap1.txt holds the last boot's report, heap2.txt the one before, up to KEPT_BOOTS. */
#define KEPT_BOOTS 4

/* Code runs from the alias at 0, which the PP5002's cache serves. 2.3 maps logical 0x04000000 to the same SDRAM and
 * keeps its uncached tables there (V: the literal 0x04533d90 at 0x12cef0, and rainbow-emu's run); Rockbox's cache
 * set-up leaves 0x04000000 to 0x1fffffff uncached (R). The core writes Apple's code through that window. */
#define RAM_WINDOW 0x04000000u
#define ALIAS(p) ((u32)(p) & ~RAM_WINDOW)
#define WORD_AT(offset) ((volatile u32 *)((offset) | RAM_WINDOW))

/* The script engine's global scope, which the global lookup 0xa10ac reads at 0x435674 + 0x84. */
#define GLOBAL_SCOPE (*(volatile u32 *)0x4356f8)
/* Extension functions take global IDs from here, above every ID 2.3's menus and lookup ranges use, as on the 4G. */
#define FIRST_EXT_ID 0x1000
#define MAX_FUNCTIONS 64
_Static_assert(LIST_FIRST_ID == FIRST_EXT_ID + MAX_FUNCTIONS, "list IDs follow the extensions'");

/* Resource types as the lookup 0x80890 takes them. */
#define TYPE_STR 0x53747220u  /* 'Str ' */
#define TYPE_MENU 0x4d656e75u /* 'Menu' */
/* Extension strings take IDs from here: 2.3's resource files hold 'Str ' IDs from -0x13b to 0x4b8f. A menu item
 * holds a label's ID in 16 bits. */
#define FIRST_STRING_ID 0x7a00
#define MAX_STRINGS 256
/* A Menu resource is a count and then items of ten words: a size word of 0x24, the kind, the item class's
 * function, the action, a word, a position code over the label's ID, three words, and the label's ID again.
 * Every menu numbers its items' position codes from 0x307. 2.3's menus have the same layout as 3.1.1's (V). */
#define ITEM_WORDS 10
#define ITEM_SIZE 0x24
#define ITEM_ACTION 3
#define ITEM_LABEL 5
/* A Settings item's value ID, whose 'Str ' the row shows on its right, as on 3.1.1 (ticket 0250, V). */
#define ITEM_VALUE 6
#define ITEM_LABEL_AGAIN 8
/* At most 32: edit_menu marks the edits it has applied in one word. */
#define MAX_ITEM_EDITS 32
#define MAX_EDITED_MENUS 4
#define MAX_MENU_ITEMS 24

/* The container core/build_ext.py writes. */
#define RBX_MAGIC 0x31584252u
/* "RBXV": the optional trailer after the image that carries the extension's version. */
#define RBX_VERSION_MAGIC 0x56584252u
#define RBX_HEADER_BYTES 0x30
#define RBX_HOOK_BYTES 36
#define RBX_SITE_NAME 24
#define MAX_IMAGE_BYTES 0x100000
#define MAX_BSS_BYTES 0x100000
#define MAX_HOOKS 64
#define RBX_NAME_BYTES 20
/* Loaded extensions the report keeps figures for, and the owners of counted heap: each extension, the core, and
 * anything else. Only the core counts heap on the 3G, since its API has no alloc yet. */
#define MAX_EXTENSIONS 24
#define OWNER_CORE MAX_EXTENSIONS
#define OWNER_OTHER (MAX_EXTENSIONS + 1)
#define N_OWNERS (MAX_EXTENSIONS + 2)
/* The first word of a counted block: this tag over its owner, then the bytes asked for. */
#define ALLOC_TAG 0x52424100u
#define ALLOC_HEADER 8
#define LOG_BYTES 4096
/* Apple's readdir takes a length in UTF-16 characters and writes UTF-8, up to three bytes a character. */
#define NAME_CHARS 64
#define NAME_BYTES (3 * NAME_CHARS + 1)

/* A sample carries each extension's heap, so a line has room for about a dozen. */
#define LINE 512
#define REPORT_BYTES (LINE * 72)
/* Sample every 10 s for the first minute, then every minute. */
#define TICK_MS 10000
#define TICKS_EARLY 6
#define TICKS_LATER 6
/* The interface task's stack holds the boot hook's frame; an event hook further than this from it is another
 * task, whose stack may be too small for the file layer. */
#define SAME_TASK_BYTES 0x10000

/* Initialised data is reloaded with the image at every boot; .bss is not, so the first hook zeroes it. */
__attribute__((section(".data"))) static u32 bss_ready = 0;
extern u8 __bss_start[], __bss_end[], __image_start[], __image_end[];

static struct {
    u32 booted;
    u32 imported;
    u32 ticks;
    u32 countdown;
    u32 last_tick_ms;
    u32 write_due;
    u32 task_sp;
    u32 len;
    u32 header_len;
    u32 last_start;
    u32 dirty;
    u32 write_errors;
    int last_error;
    u32 last_us;
    u32 wraps;
    u32 safe_boot;
} state;
static char report[REPORT_BYTES];
static char line[LINE];
static u32 line_len;

/* The script engine reads these from whatever task looks a global up: each entry is stored before the count that
 * publishes it. */
static rainbos_function functions[MAX_FUNCTIONS];
static u32 n_functions;
/* The resource lookup reads the strings from any task, published the same way. Menu item edits are added while
 * extensions load and used only once menus_ready is set after the loader, so every edit is in before any menu
 * is built. Each menu in menu_ids has the slot of the same index in edited_menus, built at its first lookup. */
static const char *strings[MAX_STRINGS];
static u32 n_strings;
static struct {
    u32 menu, after, action, label, value;
} item_edits[MAX_ITEM_EDITS];
static u32 n_item_edits;
static u32 menu_ids[MAX_EDITED_MENUS];
static u32 n_menu_ids;
static struct {
    u32 stock; /* Apple's menu the copy was built from, 0 until built */
    u32 words[1 + MAX_MENU_ITEMS * ITEM_WORDS];
} edited_menus[MAX_EDITED_MENUS];
static u32 menus_ready;
/* Every extension loaded: its file, its ID, where its block is and what the block holds. */
static struct {
    char file[NAME_BYTES];
    char id[RBX_NAME_BYTES + 1];
    u32 base, image, bss, trampolines, block, block_bytes;
} exts[MAX_EXTENSIONS];
static u32 n_exts;
/* The heap each owner holds through counted_alloc, and the most it has held. */
static u32 held[N_OWNERS], peak[N_OWNERS];
/* Every site an extension has hooked, and the extension that hooked it, an index into exts. */
static struct {
    u32 address, ext;
} hooked[MAX_HOOKS];
static u32 n_hooked;
static char load_log[LOG_BYTES];
static u32 load_len;
static u32 load_dirty;

/* clang may turn loops into calls to these, and there is no C library. */
void *memset(void *d, int c, unsigned n)
{
    volatile u8 *p = d;
    while (n--)
        *p++ = (u8)c;
    return d;
}

void *memcpy(void *d, const void *src, unsigned n)
{
    volatile u8 *p = d;
    const u8 *q = src;
    while (n--)
        *p++ = *q++;
    return d;
}

static void init(void)
{
    if (bss_ready)
        return;
    memset(__bss_start, 0, (unsigned)(__bss_end - __bss_start));
    bss_ready = 1;
}

static void put(const char *t)
{
    while (*t && line_len < LINE)
        line[line_len++] = *t++;
}

static void put_char(char c)
{
    if (line_len < LINE)
        line[line_len++] = c;
}

static void put_dec(u32 v)
{
    static const u32 pow10[] = {1000000000, 100000000, 10000000, 1000000, 100000, 10000, 1000, 100, 10, 1};
    int started = 0;
    for (int i = 0; i < 10; i++) {
        char d = '0';
        while (v >= pow10[i]) {
            v -= pow10[i];
            d++;
        }
        if (d != '0' || started || i == 9) {
            put_char(d);
            started = 1;
        }
    }
}

static void put_hex(u32 v)
{
    put("0x");
    int started = 0;
    for (int shift = 28; shift >= 0; shift -= 4) {
        u32 n = (v >> shift) & 0xf;
        if (n || started || shift == 0) {
            put_char("0123456789abcdef"[n]);
            started = 1;
        }
    }
}

static void put_kv(const char *key, u32 v)
{
    put(key);
    put_dec(v);
    put_char(' ');
}

/* Ends the line and adds it to the report. Lines are as long as their text, so a write carries no padding. Once
 * the report has no room for a line of LINE bytes, each new sample replaces the last one, which began where there
 * was that room. */
static void end_line(void)
{
    if (line_len > LINE - 1)
        line_len = LINE - 1;
    line[line_len++] = '\n';
    if (state.len + LINE > REPORT_BYTES && state.last_start >= state.header_len)
        state.len = state.last_start;
    if (state.len + line_len > REPORT_BYTES) {
        line_len = 0;
        return;
    }
    state.last_start = state.len;
    for (u32 i = 0; i < line_len; i++)
        report[state.len++] = line[i];
    line_len = 0;
    state.dirty = 1;
}

/* Milliseconds since reset. The microsecond timer wraps every 71.6 minutes; the interface task calls this several
 * times a second, often enough to count every wrap. */
static u32 uptime_ms(void)
{
    u32 us = REG32(USEC_TIMER), ms = 0;
    if (us < state.last_us)
        state.wraps++;
    state.last_us = us;
    /* No divide instruction on the ARM7TDMI, and no runtime to call. */
    for (int b = 22; b >= 0; b--)
        if (us >= 1000u << b) {
            us -= 1000u << b;
            ms += 1u << b;
        }
    return state.wraps * 4294967u + ms;
}

/* Whether music is playing. The 4G's core writes during playback whenever the disk is on; the 3G's IDE power bit
 * is not known, so the 3G's waits for the music to stop, since an open while the disk is off makes Apple's file
 * layer spin it up and wait in the interface task. */
static int playing(void)
{
    return REG32(IIS_CONFIG) & IIS_ENABLE;
}

static int external_power(void)
{
    return !(REG32(GPIOC_INPUT) & GPIOC_FIREWIRE);
}

static void put_held(u32 owner)
{
    put_dec(held[owner]);
    put_char('/');
    put_dec(peak[owner]);
    put_char(' ');
}

/* The heap RainbOS holds: the core's counted blocks, the extensions' loader blocks and what each extension holds
 * through the API, as held/most. */
static void put_rainbos_heap(void)
{
    u32 total = held[OWNER_CORE] + held[OWNER_OTHER];
    for (u32 i = 0; i < n_exts; i++)
        total += exts[i].block_bytes + held[i];
    put_kv("rainbos_heap=", total);
    put("core_heap=");
    put_held(OWNER_CORE);
    for (u32 i = 0; i < n_exts; i++) {
        put("ext.");
        put(exts[i].id);
        put_char('=');
        put_held(i);
    }
    if (peak[OWNER_OTHER]) {
        put("other=");
        put_held(OWNER_OTHER);
    }
}

static void sample(const char *event)
{
    put("event=");
    put(event);
    put_char(' ');
    put_kv("ms=", uptime_ms());
    put_kv("free=", REG32(HEAP_FREE));
    put_kv("used=", REG32(HEAP_USED));
    put_kv("allocs=", REG32(HEAP_ALLOCS));
    put_kv("write_errors=", state.write_errors);
    put("last_error=");
    if (state.last_error < 0)
        put_char('-');
    put_dec(state.last_error < 0 ? -(u32)state.last_error : (u32)state.last_error);
    put_char(' ');
    put_rainbos_heap();
    end_line();
}

static void write_report(void)
{
    if (!state.dirty || external_power())
        return;
    int fd = apple_open(apple_current_volume(), REPORT_PATH, OPEN_WRITE);
    if (fd < 0) {
        state.write_errors++;
        state.last_error = fd;
        return;
    }
    int n = apple_write(fd, report, state.len);
    if (n == (int)state.len) {
        state.dirty = 0;
    } else {
        state.write_errors++;
        state.last_error = n;
    }
    apple_close(fd);
}

static void read_hello(void)
{
    static char buf[64];
    put("read ");
    put(HELLO_PATH);
    put(": ");
    int fd = apple_open(apple_current_volume(), HELLO_PATH, OPEN_READ);
    if (fd < 0) {
        put("open error ");
        put_dec(-fd);
        end_line();
        return;
    }
    int n = apple_read(fd, buf, sizeof buf);
    apple_close(fd);
    if (n < 0) {
        put("read error ");
        put_dec(-n);
        end_line();
        return;
    }
    put_dec(n);
    put(" bytes \"");
    for (int i = 0; i < n && i < 48; i++)
        put_char(buf[i] >= 0x20 && buf[i] < 0x7f ? buf[i] : '.');
    put_char('"');
    end_line();
}

static u32 stack_here(void)
{
    u32 sp;
    __asm__ volatile("mov %0, sp" : "=r"(sp));
    return sp;
}

static u32 irq_off(void);
static void irq_restore(u32 cpsr);


/* The buttons held now, as bits that are set when held, or 0 while the hold switch is on, since hold pulls every
 * button low. */
static u32 buttons_held(void)
{
    u32 pins = REG32(GPIOA_INPUT);
    return pins & BUTTON_HOLD ? ~pins & BUTTONS_ALL : 0;
}

static void boot(void)
{
    u32 pins = REG32(GPIOA_INPUT), held_now = buttons_held();
    state.booted = 1;
    state.safe_boot = (held_now & SAFE_BOOT_COMBO) == SAFE_BOOT_COMBO;
    state.task_sp = stack_here();
    put("RainbOS 3G core heap report, format 3");
    end_line();
    put(state.safe_boot ? "safe boot: held" : "safe boot: not held");
    put(" (buttons ");
    put_hex(held_now);
    put(", gpio a ");
    put_hex(pins & 0xff);
    put(", Menu+Select, read at parse)");
    end_line();
    put("power: ");
    put(external_power() ? "external" : "battery");
    put(" (gpio c ");
    put_hex(REG32(GPIOC_INPUT) & 0xff);
    put(")");
    end_line();
    read_hello();
    state.header_len = state.len;
}

static void put_version(u32 major, u32 minor)
{
    put_dec(major);
    put_char('.');
    put_dec(minor);
}

/* The load log, RainbOS\load.txt: what the loader loaded or refused, and what extensions log. */
static void log_text(const char *t)
{
    while (*t && load_len < LOG_BYTES - 1)
        load_log[load_len++] = *t++;
    load_dirty = 1;
}

static void end_log(void)
{
    line[line_len < LINE ? line_len : LINE - 1] = 0;
    log_text(line);
    log_text("\n");
    line_len = 0;
}

static void write_load_log(void)
{
    if (!load_dirty || external_power())
        return;
    int fd = apple_open(apple_current_volume(), LOAD_PATH, OPEN_WRITE);
    if (fd < 0)
        return;
    if (apple_write(fd, load_log, load_len) == (int)load_len)
        load_dirty = 0;
    apple_close(fd);
}

static void api_log(const char *text)
{
    log_text(text);
    log_text("\n");
}

static unsigned api_register_function(rainbos_function fn)
{
    u32 n = n_functions;
    if (n == MAX_FUNCTIONS)
        return 0;
    functions[n] = fn;
    __asm__ volatile("" ::: "memory");
    n_functions = n + 1;
    return FIRST_EXT_ID + n;
}

static int api_patch_word(u32 offset, u32 expect, u32 value)
{
    volatile u32 *w = WORD_AT(offset);
    if (*w != expect) {
        put("refuse patch at ");
        put_hex(offset);
        put(": holds ");
        put_hex(*w);
        put(", not ");
        put_hex(expect);
        end_log();
        return -1;
    }
    *w = value;
    core_sync_code();
    return 0;
}

static unsigned api_register_string(const char *text)
{
    u32 n = n_strings;
    if (n == MAX_STRINGS || !text)
        return 0;
    strings[n] = text;
    __asm__ volatile("" ::: "memory");
    n_strings = n + 1;
    return FIRST_STRING_ID + n;
}

/* Adds an item to `menu` after the first item whose action word is `after`, or, with a value ID, after the first
 * whose value ID is `after`, as add_setting does (settings.c). */
int core_add_item(unsigned menu, u32 after, u32 action, unsigned label, unsigned value)
{
    u32 n = n_item_edits, slot = 0;
    while (slot < n_menu_ids && menu_ids[slot] != menu)
        slot++;
    if (n == MAX_ITEM_EDITS || slot == MAX_EDITED_MENUS) {
        put("refuse menu item for ");
        put_hex(menu);
        put(": the core's table is full");
        end_log();
        return -1;
    }
    if (slot == n_menu_ids)
        menu_ids[n_menu_ids++] = menu;
    item_edits[n].menu = menu;
    item_edits[n].after = after;
    item_edits[n].action = action;
    item_edits[n].label = label & 0xffff;
    item_edits[n].value = value & 0xffff;
    n_item_edits = n + 1;
    return 0;
}

static int api_add_menu_item(unsigned menu, u32 after, u32 action, unsigned label)
{
    return core_add_item(menu, after, action, label, 0);
}

/* The entries after 1.1, each in a file of its own; core/stubs.c gives a weak stub for each that fails. Lists and
 * Options are list.c's (list.h). */
unsigned api_register_value(rainbos_value value);
int api_add_setting(unsigned after, u32 action, unsigned label, unsigned value);
void *api_alloc(u32 bytes);
void api_free(void *block);
int api_replace_resource(u32 type, int id, const void *stock, const void *data);
int core_add_audio(unsigned order, rainbos_audio stage);
int api_on_unmount(void (*fn)(void));

/* Options' title is registered with the first option, so that a boot with none registers nothing. */
static int api_add_option(unsigned order, const struct rainbos_option *option)
{
    static unsigned title;
    if (!title && option && !(title = api_register_string("Options")))
        return -1;
    list_options_title(title);
    return list_add_option(order, option);
}

static const struct rainbos_api api = {
    RAINBOS_API_MAJOR, RAINBOS_API_MINOR, api_log, api_register_function, api_patch_word,
    api_register_string, api_add_menu_item, api_register_value, api_add_setting,
    list_open, list_redraw, list_close, api_alloc, api_free, api_replace_resource, core_add_audio,
    api_on_unmount, api_add_option,
};

/* Formats v at p, for log lines written outside the boot task, which must not share `line`. */
static char *hex_at(char *p, u32 v)
{
    int shift = 28;
    *p++ = '0';
    *p++ = 'x';
    while (shift > 0 && !(v >> shift))
        shift -= 4;
    for (; shift >= 0; shift -= 4)
        *p++ = "0123456789abcdef"[(v >> shift) & 15];
    return p;
}

static char *dec_at(char *p, u32 v)
{
    char digits[10];
    u32 n = 0;
    do
        digits[n++] = (char)('0' + v % 10);
    while (v /= 10);
    while (n)
        *p++ = digits[--n];
    return p;
}

static char *text_at(char *p, const char *t)
{
    while (*t)
        *p++ = *t++;
    return p;
}

/* Turns IRQ and FIQ off and returns the flags to give irq_restore. */
static u32 irq_off(void)
{
    u32 cpsr, off;
    __asm__ volatile("mrs %0, cpsr\n\torr %1, %0, #0xc0\n\tmsr cpsr_c, %1" : "=r"(cpsr), "=r"(off)::"memory");
    return cpsr;
}

static void irq_restore(u32 cpsr) { __asm__ volatile("msr cpsr_c, %0" ::"r"(cpsr) : "memory"); }

/* Allocates from Apple's heap and counts the bytes against owner. Any task may call it, so the counts change with
 * interrupts off. */
static void *counted_alloc(u32 owner, u32 bytes)
{
    if (bytes > 0x7fffff00u)
        return 0;
    u32 *block = apple_alloc(bytes + ALLOC_HEADER, 2);
    if (!block)
        return 0;
    block[0] = ALLOC_TAG | owner;
    block[1] = bytes;
    u32 cpsr = irq_off();
    held[owner] += bytes;
    if (held[owner] > peak[owner])
        peak[owner] = held[owner];
    irq_restore(cpsr);
    return block + 2;
}

/* Gives a counted block back. A block without the tag did not come from counted_alloc: it goes back to Apple's
 * allocator as it is, uncounted. */
static void counted_free(void *p)
{
    if (!p)
        return;
    u32 *block = (u32 *)p - 2, owner = block[0] - ALLOC_TAG;
    if ((block[0] & ~0xffu) != ALLOC_TAG || owner >= N_OWNERS) {
        apple_free(p);
        return;
    }
    u32 cpsr = irq_off();
    held[owner] -= block[1] <= held[owner] ? block[1] : held[owner];
    irq_restore(cpsr);
    block[0] = 0;
    apple_free(block);
}

/* Builds slot's menu from Apple's `stock` with every edit for it, each after the first item with its `after`
 * action, and logs the outcome. A menu whose items are not the shape the edits expect, or that would grow past
 * MAX_MENU_ITEMS, is left as Apple's: its copy's count stays 0. */
static void edit_menu(u32 slot, const u32 *stock)
{
    u32 id = menu_ids[slot], count = stock[0], edits = 0, code = 0, added = 0, used = 0, fits = 1;
    u32 *out = edited_menus[slot].words, *at = out + 1;
    char note[112], *p;
    for (u32 e = 0; e < n_item_edits; e++)
        edits += item_edits[e].menu == id;
    if (count > MAX_MENU_ITEMS || count + edits > MAX_MENU_ITEMS)
        fits = 0;
    for (u32 i = 0; fits && i < count; i++) {
        const u32 *item = stock + 1 + i * ITEM_WORDS;
        if (item[0] != ITEM_SIZE)
            fits = 0;
        else if (item[ITEM_LABEL] >> 16 > code)
            code = item[ITEM_LABEL] >> 16;
    }
    for (u32 i = 0; fits && i < count; i++) {
        const u32 *item = stock + 1 + i * ITEM_WORDS;
        memcpy(at, item, ITEM_WORDS * 4);
        at += ITEM_WORDS;
        for (u32 e = 0; e < n_item_edits; e++) {
            u32 key = item_edits[e].value ? item[ITEM_VALUE] : item[ITEM_ACTION];
            if (item_edits[e].menu != id || item_edits[e].after != key || (used >> e & 1))
                continue;
            used |= 1u << e;
            memcpy(at, item, ITEM_WORDS * 4);
            at[ITEM_ACTION] = item_edits[e].action;
            at[ITEM_LABEL] = (++code << 16) | item_edits[e].label;
            at[ITEM_LABEL_AGAIN] = item_edits[e].label;
            if (item_edits[e].value)
                at[ITEM_VALUE] = item_edits[e].value;
            at += ITEM_WORDS;
            added++;
        }
    }
    out[0] = fits ? count + added : 0;
    edited_menus[slot].stock = (u32)stock;

    p = hex_at(text_at(note, "menu "), id);
    if (!fits) {
        p = text_at(p, ": left as Apple's; its ");
        p = dec_at(p, count);
        p = text_at(p, " items and ");
        p = dec_at(p, edits);
        p = text_at(p, " added are not a menu the core can edit\n");
    } else {
        p = text_at(p, ": ");
        p = dec_at(p, added);
        p = text_at(p, " of ");
        p = dec_at(p, edits);
        p = text_at(p, edits == 1 ? " item added, " : " items added, ");
        p = dec_at(p, count + added);
        p = text_at(p, added == edits ? " items\n" : " items; the rest name an item the menu lacks\n");
    }
    *p = 0;
    log_text(note);
}

/* settings.c: answers the 'Str ' of a value ID from register_value. */
void settings_value(u32 id, u32 *result);

/* Called from hook_resource at the exit of Apple's resource lookup, 0x80890, before it returns *result: 0 if
 * nothing in the chain answered. Answers the strings extensions registered, and swaps in edited menus. Apple looks
 * resources up from early in boot, before the parse driver, and from several tasks; a menu is built with interrupts
 * off, so two tasks can't build one slot at once. */
void core_resource(u32 type, u32 id, u32 *result)
{
    init();
    if (type == TYPE_STR) {
        u32 n = id - FIRST_STRING_ID;
        if (!*result && n < *(volatile u32 *)&n_strings)
            *result = (u32)strings[n];
        settings_value(id, result);
    } else if (type == TYPE_MENU && *result && *(volatile u32 *)&menus_ready) {
        for (u32 slot = 0; slot < n_menu_ids; slot++) {
            if (menu_ids[slot] != id)
                continue;
            u32 flags = irq_off();
            if (!edited_menus[slot].stock)
                edit_menu(slot, (const u32 *)*result);
            irq_restore(flags);
            if (edited_menus[slot].stock == *result && edited_menus[slot].words[0])
                *result = (u32)edited_menus[slot].words;
            return;
        }
    }
}

/* Called from hook_lookup for every global ID the script engine does not know. Apple builds a new function object
 * on every lookup of its own functions, and the caller releases it, so this builds one per lookup too, with the
 * function object constructor, 0x129f70. The script engine looks globals up from early
 * in boot, before the parse driver, so this may be the first hook to run. */
u32 core_function_object(u32 id)
{
    init();
    u32 n = id - FIRST_EXT_ID;
    rainbos_function fn;
    if (n < *(volatile u32 *)&n_functions)
        fn = functions[n];
    else if (id - LIST_FIRST_ID < LIST_FUNCTIONS)
        fn = list_functions[id - LIST_FIRST_ID];
    else
        return 0;
    return (u32)apple_new_function(0, fn, 0, 0, GLOBAL_SCOPE, RAINBOS_TAG_ID(id));
}

struct rbx_header {
    u32 magic;
    u16 major, minor;
    u32 image, bss, init, n_hooks, n_relocs;
    char name[20];
};

/* The version trailer. A container built before versions has none, and loads as before. */
struct rbx_version {
    u32 magic;
    u16 major, minor;
};

struct rbx_hook {
    char site[RBX_SITE_NAME];
    u32 address, expect, handler;
};

static void put_site(const struct rbx_hook *h)
{
    char site[RBX_SITE_NAME + 1];
    memcpy(site, h->site, RBX_SITE_NAME);
    site[RBX_SITE_NAME] = 0;
    put(site);
    put(" at ");
    put_hex(h->address);
}

/* Starts a refusal's log line with its reason, one of a fixed list: damaged, api, duplicate, taken, differs,
 * memory or crashed. The detail follows. */
static void refuse(const char *name, const char *reason)
{
    put("refuse ");
    put(name);
    put(": ");
    put(reason);
    put(": ");
}

/* Whether word, at site, is a branch, with or without link, into the core's image: a site the core holds. */
static int core_branch(u32 site, u32 word)
{
    if ((word & 0xfe000000u) != 0xea000000u)
        return 0;
    u32 target = site + 8 + ((u32)((int)(word << 8) >> 6));
    return target >= (u32)__image_start && target < (u32)__image_end;
}

static int in_image(u32 offset, u32 image)
{
    return !(offset & 3) && offset < image && image - offset >= 4;
}

/* Whether the header's sizes are ones the loader can work with, without any sum of them overflowing. */
static int sane_header(const struct rbx_header *h)
{
    return h->n_hooks <= MAX_HOOKS && h->image <= MAX_IMAGE_BYTES && !(h->image & 3) && h->bss <= MAX_BSS_BYTES &&
           h->n_relocs <= h->image / 4 && in_image(h->init, h->image);
}

/* Whether the container's tables are unusable: a relocation or handler outside the image, or two hooks at one
 * site. Puts the reason on the log line. */
static int bad_tables(const struct rbx_header *h, const struct rbx_hook *hooks, const u32 *relocs)
{
    for (u32 i = 0; i < h->n_relocs; i++)
        if (!in_image(relocs[i], h->image)) {
            put("a relocation outside the image");
            return 1;
        }
    for (u32 i = 0; i < h->n_hooks; i++) {
        if (!in_image(hooks[i].handler, h->image)) {
            put("a hook handler outside the image");
            return 1;
        }
        for (u32 j = 0; j < i; j++)
            if (hooks[j].address == hooks[i].address) {
                put("two hooks at ");
                put_site(&hooks[i]);
                return 1;
            }
    }
    return 0;
}

static const char *owner_of(u32 address)
{
    for (u32 i = 0; i < n_hooked; i++)
        if (hooked[i].address == address)
            return exts[hooked[i].ext].file;
    return 0;
}

/* The extension already loaded with this ID, or -1. */
static int loaded_id(const char *id)
{
    for (u32 i = 0; i < n_exts; i++) {
        u32 c = 0;
        while (c < RBX_NAME_BYTES && exts[i].id[c] == id[c] && id[c])
            c++;
        if (c == RBX_NAME_BYTES || exts[i].id[c] == id[c])
            return (int)i;
    }
    return -1;
}

/* Loads one container: checks its header, its tables, its API version, and that every hook site is free and holds
 * the instruction it expects; copies the image into the heap and relocates it, builds a trampoline for each hook,
 * calls the extension's init, and then points each site at its trampoline. A refused extension changes nothing.
 * The file comes from a volume any computer can write, so nothing in it is trusted. */
static void load_extension(const char *name)
{
    static char path[sizeof EXT_DIR + NAME_BYTES];
    struct rbx_header h;
    u32 n = 0;
    for (const char *p = EXT_DIR; *p;)
        path[n++] = *p++;
    path[n++] = '\\';
    for (const char *p = name; *p && n < sizeof path - 1;)
        path[n++] = *p++;
    path[n] = 0;

    int fd = apple_open(apple_current_volume(), path, OPEN_READ);
    if (fd < 0) {
        refuse(name, "damaged");
        put("open error ");
        put_dec(-fd);
        end_log();
        return;
    }
    if (apple_read(fd, &h, sizeof h) != (int)sizeof h || h.magic != RBX_MAGIC) {
        apple_close(fd);
        refuse(name, "damaged");
        put("not a RainbOS extension");
        end_log();
        return;
    }
    if (h.major != RAINBOS_API_MAJOR || h.minor > RAINBOS_API_MINOR) {
        apple_close(fd);
        refuse(name, "api");
        put("built for API ");
        put_version(h.major, h.minor);
        put(", the core has ");
        put_version(RAINBOS_API_MAJOR, RAINBOS_API_MINOR);
        end_log();
        return;
    }
    if (!sane_header(&h)) {
        apple_close(fd);
        refuse(name, "damaged");
        put("its header gives sizes the loader does not accept");
        end_log();
        return;
    }
    char id[RBX_NAME_BYTES + 1];
    memcpy(id, h.name, RBX_NAME_BYTES);
    id[RBX_NAME_BYTES] = 0;
    int twin = loaded_id(id);
    if (twin >= 0) {
        apple_close(fd);
        refuse(name, "duplicate");
        put(id);
        put(" is loaded from ");
        put(exts[twin].file);
        end_log();
        return;
    }
    if (h.n_hooks > MAX_HOOKS - n_hooked || n_exts == MAX_EXTENSIONS) {
        apple_close(fd);
        refuse(name, "memory");
        if (n_exts == MAX_EXTENSIONS) {
            put("the core's table of ");
            put_dec(MAX_EXTENSIONS);
            put(" extensions is full");
        } else {
            put_dec(h.n_hooks);
            put(" hooks, and the core's table has ");
            put_dec(MAX_HOOKS - n_hooked);
            put(" left");
        }
        end_log();
        return;
    }
    u32 rest = h.n_hooks * RBX_HOOK_BYTES + h.n_relocs * 4 + h.image;
    u8 *file = counted_alloc(OWNER_CORE, rest);
    int got = file ? apple_read(fd, file, rest) : 0;
    struct rbx_version version = {0};
    if (got != (int)rest || apple_read(fd, &version, sizeof version) != (int)sizeof version)
        version.magic = 0;
    apple_close(fd);
    if (got != (int)rest) {
        counted_free(file);
        refuse(name, file ? "damaged" : "memory");
        put(file ? "the file is shorter than its header says, " : "out of memory for ");
        put_dec(rest + (file ? sizeof h : 0));
        put(" bytes");
        end_log();
        return;
    }
    u32 file_bytes = sizeof h + rest, file_sum = crash_sum(file, rest, crash_sum(&h, sizeof h, CRASH_SUM_START));
    if (version.magic == RBX_VERSION_MAGIC) {
        file_bytes += sizeof version;
        file_sum = crash_sum(&version, sizeof version, file_sum);
    }
    if (crash_skipped(name, file_bytes, file_sum)) {
        counted_free(file);
        refuse(name, "crashed");
        put("it crashed the player (RainbOS\\crash.txt); a changed file loads again");
        end_log();
        return;
    }
    const struct rbx_hook *hooks = (const struct rbx_hook *)file;
    const u32 *relocs = (const u32 *)(file + h.n_hooks * RBX_HOOK_BYTES);
    const u8 *image = file + h.n_hooks * RBX_HOOK_BYTES + h.n_relocs * 4;
    refuse(name, "damaged");
    if (bad_tables(&h, hooks, relocs)) {
        end_log();
        counted_free(file);
        return;
    }
    line_len = 0;
    for (u32 i = 0; i < h.n_hooks; i++) {
        const char *owner = owner_of(hooks[i].address);
        u32 now = *WORD_AT(hooks[i].address);
        int core = !owner && now != hooks[i].expect && core_branch(hooks[i].address, now);
        if (owner || core || now != hooks[i].expect) {
            refuse(name, owner || core ? "taken" : "differs");
            put_site(&hooks[i]);
            if (owner || core) {
                put(" is taken by ");
                put(owner ? owner : "the core");
            } else {
                put(" holds ");
                put_hex(now);
                put(", not ");
                put_hex(hooks[i].expect);
            }
            end_log();
            counted_free(file);
            return;
        }
    }

    u32 tramp_words = (u32)(ext_trampoline_end - ext_trampoline);
    u32 bytes = h.image + h.bss + h.n_hooks * tramp_words * 4;
    u8 *block = apple_alloc(bytes, 2);
    if (!block) {
        counted_free(file);
        refuse(name, "memory");
        put("out of memory for ");
        put_dec(bytes);
        put(" bytes");
        end_log();
        return;
    }
    u32 base = ALIAS(block);
    memcpy(block, image, h.image);
    memset(block + h.image, 0, h.bss);
    for (u32 i = 0; i < h.n_relocs; i++)
        *(u32 *)(block + relocs[i]) += base;
    u32 *tramps = (u32 *)(block + h.image + h.bss);
    for (u32 i = 0; i < h.n_hooks; i++) {
        u32 *t = tramps + i * tramp_words;
        memcpy(t, ext_trampoline, tramp_words * 4);
        t[ext_trampoline_displaced - ext_trampoline] = hooks[i].expect;
        t[ext_trampoline_return - ext_trampoline] = hooks[i].address + 4;
        t[ext_trampoline_handler - ext_trampoline] = base + hooks[i].handler;
    }
    put("load ");
    put(name);
    if (version.magic == RBX_VERSION_MAGIC) {
        put(" version ");
        put_version(version.major, version.minor);
    }
    put(": API ");
    put_version(h.major, h.minor);
    put(", ");
    put_dec(h.n_hooks);
    put(h.n_hooks == 1 ? " hook, " : " hooks, ");
    put_dec(bytes);
    put(" bytes at ");
    put_hex((u32)block);
    end_log();

    u32 me = n_exts;
    for (u32 c = 0; c < NAME_BYTES; c++)
        if (!(exts[me].file[c] = name[c]))
            break;
    memcpy(exts[me].id, id, sizeof id);
    exts[me].base = base;
    exts[me].image = h.image;
    exts[me].bss = h.bss;
    exts[me].trampolines = bytes - h.image - h.bss;
    exts[me].block = (u32)block;
    exts[me].block_bytes = bytes;
    n_exts = me + 1;
    crash_loaded(base, bytes, exts[me].file, file_bytes, file_sum);

    core_sync_code();
    ((void (*)(const struct rainbos_api *))(base + h.init))(&api);
    for (u32 i = 0; i < h.n_hooks; i++) {
        u32 site = hooks[i].address, tramp = ALIAS(tramps + i * tramp_words);
        *WORD_AT(site) = 0xea000000 | (((tramp - (site + 8)) >> 2) & 0xffffff);
        hooked[n_hooked].address = site;
        hooked[n_hooked].ext = me;
        n_hooked++;
        put("hook ");
        put_site(&hooks[i]);
        end_log();
    }
    counted_free(file);
    core_sync_code();
}

static int is_extension(const char *name)
{
    u32 n = 0;
    while (name[n])
        n++;
    if (n < 5)
        return 0;
    const char *ext = name + n - 4;
    return ext[0] == '.' && (ext[1] | 0x20) == 'r' && (ext[2] | 0x20) == 'b' && (ext[3] | 0x20) == 'x';
}

/* Loads every .rbx file in RainbOS\ext, in the order the directory lists them. */
static void load_extensions(void)
{
    static char name[NAME_BYTES];
    put("RainbOS 3G loader, API ");
    put_version(RAINBOS_API_MAJOR, RAINBOS_API_MINOR);
    end_log();
    if (state.safe_boot) {
        put("safe boot: held, no extensions loaded");
        end_log();
        return;
    }
    list_install();
    int dir = apple_opendir(apple_current_volume(), EXT_DIR, 0, 0, 0);
    if (dir < 0) {
        put("no ");
        put(EXT_DIR);
        put(" folder (error ");
        put_dec(-dir);
        put(")");
        end_log();
        return;
    }
    while (apple_readdir(dir, name, NAME_CHARS) >= 0)
        if (is_extension(name))
            load_extension(name);
    apple_closedir(dir);
}

/* The report's lines on where RainbOS's code and data are: the core's, outside the heap, and each loaded
 * extension's block in the heap. Part of the header, so a full report keeps them. */
static void report_memory(void)
{
    put("core: image=");
    put_dec((u32)(__image_end - __image_start));
    put(" bss=");
    put_dec((u32)(__bss_end - __bss_start));
    put(" at=");
    put_hex((u32)__image_start);
    put(" where=static, after Apple's image, outside the heap");
    end_line();
    for (u32 i = 0; i < n_exts; i++) {
        put("ext ");
        put(exts[i].file);
        put(": id=");
        put(exts[i].id);
        put(" image=");
        put_dec(exts[i].image);
        put(" bss=");
        put_dec(exts[i].bss);
        put(" trampolines=");
        put_dec(exts[i].trampolines);
        put(" block=");
        put_dec(exts[i].block_bytes);
        put(" at=");
        put_hex(exts[i].block);
        put(" where=heap");
        end_line();
    }
    state.header_len = state.len;
}

/* RainbOS\<stem><n>.txt, or RainbOS\<stem>.txt for 0. */
static const char *kept_path(char *path, const char *stem, u32 n)
{
    u32 at = 0;
    for (const char *p = "RainbOS\\"; *p;)
        path[at++] = *p++;
    for (const char *p = stem; *p;)
        path[at++] = *p++;
    if (n)
        path[at++] = (char)('0' + n);
    for (const char *p = ".txt"; *p;)
        path[at++] = *p++;
    path[at] = 0;
    return path;
}

/* Copies a file of up to `size` bytes. A missing source leaves the destination as it is. */
static void copy_file(const char *from, const char *to, char *buf, u32 size)
{
    int fd = apple_open(apple_current_volume(), from, OPEN_READ);
    if (fd < 0)
        return;
    int n = apple_read(fd, buf, size);
    apple_close(fd);
    if (n < 0)
        return;
    fd = apple_open(apple_current_volume(), to, OPEN_WRITE);
    if (fd < 0)
        return;
    apple_write(fd, buf, (u32)n);
    apple_close(fd);
}

/* Moves the earlier boots' logs one step along the chain before this boot rewrites heap.txt and load.txt. A try
 * at disk mode that boots the menus instead would otherwise replace the logs of the session before it. */
static void keep_earlier_boots(void)
{
    static const char *const stems[] = {"heap", "load"};
    char from[24], to[24];
    if (external_power())
        return;
    char *buf = counted_alloc(OWNER_CORE, REPORT_BYTES);
    if (!buf)
        return;
    for (u32 s = 0; s < 2; s++)
        for (u32 n = KEPT_BOOTS; n > 0; n--)
            copy_file(kept_path(from, stems[s], n - 1), kept_path(to, stems[s], n), buf, REPORT_BYTES);
    counted_free(buf);
}

/* The database parse driver starts: the volume is mounted. Runs once a boot, though the driver runs again after
 * a sync. */
void core_boot(u32 driver)
{
    (void)driver;
    init();
    if (state.booted)
        return;
    boot();
    crash_boot(api_log);
    load_extensions();
    menus_ready = 1;
    report_memory();
    sample("boot");
    keep_earlier_boots();
    write_report();
    write_load_log();
}

/* About's Version row. build.py passes the release's version, or "dev". */
#ifndef RAINBOS_VERSION
#define RAINBOS_VERSION "dev"
#endif

/* Called from hook_about_version with Apple's version, "2.3", formatted in its buffer of 100 bytes; replaces it
 * with "RainbOS <version>", or "RainbOS safe" after a safe start, as on every model. 2.3's row is narrower than
 * 3.1.1's, but "RainbOS 0.10" still leaves Apple's label "Version" whole. */
void core_about_version(char *text)
{
    static const char version[] = "RainbOS " RAINBOS_VERSION;
    static const char safe[] = "RainbOS safe";
    init();
    const char *row = state.safe_boot ? safe : version;
    u32 i = 0;
    do
        text[i] = row[i];
    while (row[i++]);
}

/* Apple's Artists count, 0xefdec, as an Artists list opens: no extension list shows from here on. */
void core_artists_recount(void)
{
    init();
    list_left();
}

void core_import(void)
{
    init();
    if (state.imported)
        return;
    state.imported = 1;
    sample("import");
}

/* Every event the interface task receives. Samples every TICK_MS and writes then, or during playback at the first
 * event after that finds the music stopped. Only from the task whose stack the
 * parse driver ran on: without that reference there is no way to tell this task from another, so if the parse
 * driver never ran, nothing is written. */
void core_event(void)
{
    crash_poll();
    init();
    if (!state.booted)
        return;
    u32 sp = stack_here();
    if (sp > state.task_sp + SAME_TASK_BYTES || sp + SAME_TASK_BYTES < state.task_sp)
        return;
    u32 now = uptime_ms();
    if (now - state.last_tick_ms >= TICK_MS) {
        state.last_tick_ms = now;
        state.ticks++;
        if (state.ticks <= TICKS_EARLY || ++state.countdown == TICKS_LATER) {
            state.countdown = 0;
            sample("tick");
        }
        state.write_due = 1;
    }
    if (!state.write_due || playing())
        return;
    state.write_due = 0;
    write_report();
    write_load_log();
}
