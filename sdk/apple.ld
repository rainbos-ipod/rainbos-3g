/* The RainbOS 3G symbol file: Apple's RetailOS 2.3 functions and the named hook sites, by address in the code alias
 * at 0, where osos runs. Names and addresses only, never Apple's bytes. It is a linker script, so the core and
 * extensions bind to it directly.
 *
 * Every name is the one rainbos-4g's sdk/apple.ld gives the same function or site in 3.1.1, and means what it means
 * there unless the note says how 2.3 differs; each line names the 3.1.1 address. Only the addresses
 * docs/research/3g-core-address-map.md marks V (read in 2.3's image and checked against 3.1.1) are here. The names
 * that map marks I, not found or absent are left out, so an extension that needs one does not link for the 3G until
 * it is found and checked. */

apple_current_volume        = 0xb1d50; /* 3.1.1 0xa2b60 */
apple_open                  = 0xb2630; /* 3.1.1 0xa33d4; the body 3.1.1's 0xa33d4 branches to; 2.3 has no branch in
                                          front */
apple_read                  = 0xb26dc; /* 3.1.1 0xa34a8; read, write and seek share their first nine instructions; the
                                          callers tell them apart */
apple_write                 = 0xb2d80; /* 3.1.1 0xa38e4 */
apple_close                 = 0xb1358; /* 3.1.1 0xa2188 */
apple_opendir               = 0xb2bf0; /* 3.1.1 0xa3790; takes three arguments in 2.3, where 3.1.1's takes five; the
                                          core's extra zeros are harmless */
apple_readdir               = 0xb1b04; /* 3.1.1 0xa2970 */
apple_closedir              = 0xb1c4c; /* 3.1.1 0xa2a90 */
apple_resource              = 0x7d33c; /* 3.1.1 0x72a88 */
apple_alloc                 = 0xe9a08; /* 3.1.1 0xd97b8; same (bytes, kind) shape */
apple_free                  = 0xe9c0c; /* 3.1.1 0xd9a50 */
apple_new_function          = 0x129f70; /* 3.1.1 0x12e894; the fifth and sixth arguments sit at the same stack offsets */
apple_store_ref             = 0xf7f64; /* 3.1.1 0xe7658 */
apple_script_scope          = 0x4356f8; /* 3.1.1 0x1041bab4: the word the global lookup 0xa10ac reads at 0x435674 + 0x84 */
apple_find_global           = 0xa12f8; /* 3.1.1 0x94bd0; calls the lookup 0xa10ac and then 0x1293b8, as 3.1.1's calls
                                          0x949d0 and 0x12ddd4 */
apple_call                  = 0x1296fc; /* 3.1.1 0x12e068 */
apple_title_save            = 0x1fc74; /* 3.1.1 0x1ba10; same eight words */
apple_title                 = 0x1fabc; /* 3.1.1 0x1b848; same eight words */
apple_clear_key             = 0x1fc44; /* 3.1.1 0x1b9e0; calls vtable + 0xf8 where 3.1.1 calls + 0xfc */
apple_on_key                = 0x1fbc8; /* 3.1.1 0x1b964; same eight words */
apple_on_enter              = 0x1fb88; /* 3.1.1 0x1b924; calls vtable + 0x120 where 3.1.1 calls + 0x124; Artists'
                                          action calls it with its on-enter handler 0x783 (E, ticket 0261) */
apple_on_return             = 0x1fd00; /* 3.1.1 0x1ba9c; calls vtable + 0x130 where 3.1.1 calls + 0x138 */
apple_list_header           = 0x1fd3c; /* 3.1.1 0x1bad8; same eight words */
apple_artists_count         = 0xefdec; /* 3.1.1 0xe0498 */
apple_read_string_element   = 0xc62f8; /* 3.1.1 0xb8880 */
apple_pool_text             = 0x820b4; /* 3.1.1 0x76c90; called with the database's artist pool at + 0xdc, as on 3.1.1 */
apple_hold_pools            = 0xa5054; /* 3.1.1 0x98b48 */
apple_release_pools         = 0xef76c; /* 3.1.1 0xdfa74 */
apple_browse_keep           = 0x58440; /* 3.1.1 0x4e028 */
apple_record_artist         = 0x83d20; /* 3.1.1 0x78604; called from the keep test at 0x584ec; reads the pool index at
                                          record + 0x24 (3.1.1 + 0x28) */
site_about_version_counted  = 0x81a94; /* 3.1.1 0x766d4; `mov r1, r6` before the call to 0x50668 (3.1.1 0x47e38); the
                                          counted string is at sp + 0x68 as on 3.1.1 */
site_parse_start            = 0xe4064; /* 3.1.1 0xd31b4 */
site_artist_count           = 0x7c1c4; /* 3.1.1 0x71598; `ldreq r0, [r4, #0x884]` (3.1.1 + 0xa90) */
site_artist_choose          = 0xd53b8; /* 3.1.1 0xc55b0; same `cmp r0, r1` */
site_keep_artist            = 0x584f0; /* 3.1.1 0x4e0c8; after the call to 0x83d20, the 2.3 record-artist; reads `ldrh
                                          r3, [sb, #0x68]` where 3.1.1 reads [r7, #0x70], so the manager's chosen-artist
                                          field moves from + 0x270 to + 0x268 */
site_shuffle_albums         = 0xe1220; /* 3.1.1 0xd0b30; same `ldrb r2, [r0, #0x92]`, so the settings' + 0x92 and + 0x93
                                          are where 3.1.1 has them */
site_eq_presets_made        = 0xa41e8; /* 3.1.1 0x98134; `mov r0, r6`; the library is in r5 here and its preset-ready
                                          byte at + 0xbbe (3.1.1 + 0xbc2) */
apple_eq_preset_add         = 0xc8a14; /* 3.1.1 0xbaa5c */
apple_eq_preset_choose      = 0xd5c0c; /* 3.1.1 0xc5cf0 */
apple_list_row              = 0x1f9cc; /* 3.1.1 0x1b758; calls vtable + 0x108 where 3.1.1 calls + 0x10c */
apple_view_find             = 0x66d94; /* 3.1.1 0x5d4e4 */
apple_list_select           = 0xd609c; /* 3.1.1 0xc60ac */
site_list_wheel             = 0x9106c; /* 3.1.1 0x86700; `cmp r4, #0`: rows in r4 and the list in r5, swapped from 3.1.1 */
apple_list_event            = 0x8ce34; /* 3.1.1 0x8150c */
apple_list_draw             = 0x664dc; /* 3.1.1 0x5cdc4 */
apple_view_invalidate       = 0x9d680; /* 3.1.1 0x9107c */
apple_wheel_click           = 0x6caec; /* 3.1.1 0x625f4; a `b` to 0xf461c, as 3.1.1's is a `b` to its click */
apple_timer_init            = 0x974bc; /* 3.1.1 0x8bddc */
apple_timer_period          = 0xdca54; /* 3.1.1 0xcdd84 */
apple_timer_start           = 0xe3a3c; /* 3.1.1 0xd2bd0 */
apple_timer_stop            = 0xe4954; /* 3.1.1 0xd3aa0 */
apple_gc_clip               = 0xd89ec; /* 3.1.1 0xc9c2c */
apple_gc_new                = 0x100304; /* 3.1.1 0xf745c; allocates the same 0x44 bytes */
apple_gc_view               = 0x71e04; /* 3.1.1 0x66efc */
apple_gc_colour             = 0xd9970; /* 3.1.1 0xcac3c; copies the three bytes to gc + 0x11 inline, as 3.1.1's does
                                          through a copy */
apple_gc_fill               = 0xb40c0; /* 3.1.1 0xa4a38 */
apple_gc_done               = 0x10a4e4; /* 3.1.1 0x102318 */
apple_seek                  = 0xb2844; /* 3.1.1 0xa3588; whence values not checked */
apple_copybits              = 0xe684c; /* 3.1.1 0xd6f6c */
site_np_string              = 0x7f70c; /* 3.1.1 0x7492c; the same switch over 0x33xx IDs with 'VMax'/'VMin' tags; field
                                          offsets inside the provider not checked */
site_text_drawn             = 0x64e8c; /* 3.1.1 0x5bac0 */
site_event                  = 0x88e9c; /* 3.1.1 0x7cdf0; same `cmp r4, #0` */
apple_request_position      = 0xec490; /* 3.1.1 0xdc944 */
site_gl_prefs_save          = 0xb7590; /* 3.1.1 0xa79e8; same `cmpne r1, #0`; the flag at + 0xb4c (3.1.1 + 0xb50) */
site_gl_wav_short           = 0x5993c; /* 3.1.1 0x4f0d0; same `mov r5, r6` */
site_gl_import              = 0xc4b24; /* 3.1.1 0xb693c; same `movs r4, r0` in the track importer 0xc4a68 */
site_import_tracks          = 0xc4a68; /* 3.1.1 0xb6748 */
site_import_kind            = 0xc4e68; /* 3.1.1 0xb6c14; `cmp r0, #0xc`: 2.3's importer switches on mhod kinds 0 to 12
                                          only, where 3.1.1's goes to 17; the kind is read from sp + 0x414 (3.1.1 sp +
                                          0x418) */
apple_browse_nth            = 0x78d60; /* 3.1.1 0x6e400; reads the order cache at list + 0x250 (3.1.1 + 0x264), entries
                                          from + 0xc (3.1.1 + 0x10), and the track count as a word at root + 0x2c (3.1.1
                                          a halfword at + 0x2e) */
apple_file_tell             = 0x40350; /* 3.1.1 0x39d90 */
apple_text_width            = 0xe7f24; /* 3.1.1 0xd82a4 */
apple_hold_add              = 0xc0b30; /* 3.1.1 0xb1cd4; browse member 0xe9 (3.1.1 0xf0) through 0xc0ce8, which
                                          every list's hold of Select calls (E); ticket 0179's 0xc0a60 is 3.1.1's
                                          0xb1c0c, member 0xea (3.1.1 0xf1), corrected in ticket 0261 */
apple_add_row               = 0x4fb50; /* 3.1.1 0x472f0 */
apple_add_all               = 0x51250; /* 3.1.1 0x48878 */
apple_play_order            = 0x849a4; /* 3.1.1 0x79418; reads the manager's + 0x86c (3.1.1 + 0xa74) and has six orders,
                                          not seven */
apple_remove                = 0x5b2ec; /* 3.1.1 0x515e0 */
apple_list_build_order      = 0x40ef4; /* 3.1.1 0x3a768 */
apple_list_resolve_order    = 0xa96ec; /* 3.1.1 0x9afbc */
apple_list_valid            = 0xba364; /* 3.1.1 0xaa4f4 */
apple_list_free_cache       = 0x5eb7c; /* 3.1.1 0x53a4c */
site_marquee_pause          = 0xe393c; /* 3.1.1 0xd2ad4; 2.3's pause timer 0xe38e8 has no 3/10 rule: it sets the timer
                                          to the start pause at + 0xe0 (`ldr r1, [r4, #0xe0]`) directly; view fields sit
                                          4 bytes lower than 3.1.1's (+ 0xec width, + 0x120 pause byte) */
apple_play_row              = 0xb7468; /* 3.1.1 0xa781c */
apple_play_seek             = 0xb9aa8; /* 3.1.1 0xa9c14 */

/* Hold Menu, ticket 0249. 2.3's start-up script 0x6e9 binds the hold of Menu, (2, 0x6e), to script 0x78f, as
   3.1.1's 1928 binds it to 2120; 0x78f's code is 3.1.1's with 2.3's IDs, G[0x8ea].member[0xcb](arg0), then return
   true. Its code-length half-word and first 14 code bytes are the four words from here. Bytecode, not an
   instruction, so not a site. The IDs it names, and the two scripts the new code calls, by the alignment of 2.3's
   script program with 3.1.1's (each script's code is 3.1.1's with 2.3's IDs). */
apple_script_hold_menu = 0x196e58; /* 3.1.1 0x1bb168 */
apple_global_hold      = 0x8ea;    /* 3.1.1 G[0x9ac], the hold handler's object */
apple_member_backlight = 0xcb;     /* 3.1.1 0xcd, its member, the backlight toggle 0x78f runs */
apple_function_quiet   = 0x6b2;    /* 3.1.1 0x74c (1868), (function): runs it with screen animations off */
apple_function_home    = 0x6a4;    /* 3.1.1 0x73f (1855): unwinds the screen history to the main menu's node, through
                                      the unwind 0xbac80 (3.1.1 0xaad88) */

/* Lists, Options and Up Next, ticket 0261 (docs/research/3g-core-address-map.md, "Lists and Options on 2.3"). Script
   and resource IDs by aligning 2.3's script program with 3.1.1's, each checked in rainbow-emu. */
apple_global_controller      = 0x8de;  /* 3.1.1 G[0x99d], the screen controller */
apple_global_list            = 0x8df;  /* 3.1.1 G[0x99e], the list */
apple_global_browse          = 0x8eb;  /* 3.1.1 G[0x9ad], the browse object */
apple_function_default_keys  = 0x6f9;  /* 3.1.1 0x79e: restores Play/Pause's default keys */
apple_function_push          = 0x6b0;  /* 3.1.1 0x74a: (screen) pushes a screen */
apple_function_back          = 0x6aa;  /* 3.1.1 0x744: Menu's back */
apple_function_artists       = 0x781;  /* 3.1.1 0x83a: Music > Artists, the item's action */
apple_function_audiobooks    = 0x764;  /* 3.1.1 0x812: Music > Audiobooks, the item's action */
apple_menu_music             = 0x25b9; /* 3.1.1 0x25ee: Menu: Music, seven items ending with Audiobooks */
apple_view_artists           = 0x25da; /* 3.1.1 0x2610: View: the Artists list screen */
apple_view_albums            = 0x25d9; /* 3.1.1 0x260f: View: the Albums list screen */
apple_view_genres            = 0x25dc; /* 3.1.1 0x2612: View: the Genres list screen */
apple_view_playlists         = 0x25d7; /* 3.1.1 0x260d: View: the Playlists list screen */
apple_view_list_header       = 0x25e5; /* 3.1.1 0x261d: View: the header above a list */
apple_view_title             = 0x25e7; /* 3.1.1 0x261f: View: the title element a list screen's title goes in */
/* Apple's copy of one entry into a list, 3.1.1's 0x47ea4 with its check and body in one function: the same
   (entry, list, position, 0) -> the copy, or 0, where position 0 is the end or points at {root, after}; 0x4fb50
   (apple_add_row) and 0x51250 (apple_add_all) call it as 3.1.1's copies call 0x47ea4. */
site_append                  = 0x506ec; /* 3.1.1 0x47ea4; push {r4-fp, lr}: r0 the entry, r1 the target, r2 the
                                           position */
apple_append                 = 0x506ec; /* 3.1.1 0x47ea4 */
