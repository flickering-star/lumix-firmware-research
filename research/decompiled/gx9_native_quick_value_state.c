/* Original GX9 1.5 menu value/child helpers, complete research C.
 * Not installed or executed. The value transition keeps the original import;
 * the separate child-lookup body documents that native interface too.
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
extern u32 native_0413c7f2(u32,u32);

/* Original0414dc5a..0414dc86, end exclusive. */
u32 gx9_native_menu_value_begin(u32 value) {
    volatile u8 *state=(void *)0x0613b0e2u;
    u32 selected,root;
    if (state[8]!=1u) return 0;
    selected=*(volatile u16 *)state;
    root=*(volatile u32 *)(state+10u);
    if (!native_0413c7f2(root,selected)) return 0;
    state[8]=2u;
    *(volatile u16 *)(state+2u)=(u16)value;
    return 1;
}

struct gx9_native_value_option {u16 identifier;u8 state,flags;u32 child;};
/* Original0413c7f2..0413c810, end exclusive: returns the child pointer,
 * not a Boolean state. The key stays32 bits; high bits are not truncated.
 */
u32 gx9_native_menu_child_get(const volatile struct gx9_native_value_option *row,
        u32 identifier) {
    u16 current;
    if (!row) return 0;
    current=row->identifier;
    while (current!=0xffffu) {
        if (current==identifier) return row->child;
        ++row;
        current=row->identifier;
    }
    return 0;
}
