/* The API entries after 1.1 that the 3G's core does not have yet. Each is weak and fails as its entry does when the
 * core's table is full, or does nothing; the file that gives an entry for real overrides its stub. RAINBOS_API_MINOR
 * in sdk/rainbos.h says which entries are real, and which below it are not yet (settings.c gives 1.2, audio.c 1.6). */

#include "rainbos.h"

typedef rainbos_u32 u32;

#define WEAK __attribute__((weak))

WEAK unsigned api_register_value(rainbos_value value)
{
    (void)value;
    return 0;
}

WEAK int api_add_setting(unsigned after, u32 action, unsigned label, unsigned value)
{
    (void)after, (void)action, (void)label, (void)value;
    return -1;
}

WEAK int list_open(const struct rainbos_list *list)
{
    (void)list;
    return -1;
}

WEAK void list_redraw(unsigned row)
{
    (void)row;
}

WEAK void list_close(void)
{
}

WEAK void *api_alloc(u32 bytes)
{
    (void)bytes;
    return 0;
}

WEAK void api_free(void *block)
{
    (void)block;
}

WEAK int api_replace_resource(u32 type, int id, const void *stock, const void *data)
{
    (void)type, (void)id, (void)stock, (void)data;
    return -1;
}

WEAK int core_add_audio(unsigned order, rainbos_audio stage)
{
    (void)order, (void)stage;
    return -1;
}

WEAK int api_on_unmount(void (*fn)(void))
{
    (void)fn;
    return -1;
}

WEAK int api_add_option(unsigned order, const struct rainbos_option *option)
{
    (void)order, (void)option;
    return -1;
}
