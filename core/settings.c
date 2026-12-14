/* API 1.2 on 2.3: register_value and add_setting (ticket 0250).
 *
 * 2.3's Settings rows are 3.1.1's: an item's word 6 is a value ID, and the row draws the text Apple's resource
 * lookup answers for 'Str ' and that ID on its right, or the arrow when 'BMap' and that ID answer one (V, read in
 * the emulator: Shuffle looks up 'Str ' 0x27a9, which a provider in the chain answers with "Off", 'Str ' 0x27aa).
 * So the 4G's design ports whole: add_setting adds a copy of the item whose value ID is `after`, with the
 * extension's action, label and value ID, and the core answers 'Str ' for that value ID at the lookup's exit with
 * the text of the string the extension's function names. The value IDs here are their own range below the
 * registered strings', since nothing in 2.3 answers 'Str ' IDs above 0x4b8f (E, 0247). */

#include "rainbos.h"

typedef rainbos_u32 u32;

extern u32 apple_resource(u32 type, int id);
extern void core_sync_code(void);
extern int core_add_item(unsigned menu, u32 after, u32 action, unsigned label, unsigned value);

#define TYPE_STR 0x53747220u /* 'Str ' */
#define SETTINGS_MENU 0x278d
#define FIRST_VALUE_ID 0x7900
#define MAX_VALUES 64

static rainbos_value values[MAX_VALUES];
static u32 n_values;

unsigned api_register_value(rainbos_value value)
{
    u32 n = n_values;
    if (n == MAX_VALUES || !value)
        return 0;
    values[n] = value;
    __asm__ volatile("" ::: "memory");
    n_values = n + 1;
    return FIRST_VALUE_ID + n;
}

int api_add_setting(unsigned after, u32 action, unsigned label, unsigned value)
{
    return value ? core_add_item(SETTINGS_MENU, after, action, label, value) : -1;
}

/* From core_resource, for a 'Str ' lookup: answers a value ID with the text of the string its function names, an
 * Apple string looked up again so that it comes in the chosen language, or one an extension registered. A value
 * naming another value gets no text, so lookups nest at most once.
 *
 * A row's value is looked up when the row draws, and Apple redraws the row after its action runs, on the CPU. The
 * action has just changed what the extension keeps, which an audio stage on the COP may read; committing the
 * CPU's cache here puts it in memory, where the COP reads it (I: the PP5002's cache behaviour needs a player). */
void settings_value(u32 id, u32 *result)
{
    u32 n = id - FIRST_VALUE_ID;
    if (*result || n >= *(volatile u32 *)&n_values)
        return;
    u32 shown = values[n]() & 0xffff;
    if (shown && shown - FIRST_VALUE_ID >= MAX_VALUES)
        *result = apple_resource(TYPE_STR, (short)shown);
    core_sync_code();
}
