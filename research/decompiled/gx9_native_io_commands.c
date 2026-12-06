/* Research C for eighteen complete GX9 1.5 command-byte emitters and their
 * native read-program constructor.
 * These are the INTERNAL peripheral sequencer format, not USB commands.
 * Original native callers use a separate stack argument record and command
 * output buffer. This C retains those nonaliasing caller contracts; it is not
 * an installed patch or a claim of instruction-identical compilation.
 * Little-endian ARM32, matching the original parameter-record layout.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
struct command {u8 *out;u32 field_04,field_08,field_0c,field_10;};
typedef char io_command_layout[(sizeof(void *)==4 && sizeof(struct command)==20)?1:-1];
static u32 size(u16 *written,u32 n) {*written=(u16)n;return n;}
static void value_bytes(u8 *out,u32 value) {
    out[0]=(u8)value;out[1]=(u8)(value>>8);out[2]=(u8)(value>>16);out[3]=(u8)(value>>24);
}

/*0416575e..04165768*/
u32 gx9_io_emit_00(u8 *out,u16 *written) {out[0]=0;return size(written,1);}
/*04165768..0416577c*/
u32 gx9_io_emit_35(const struct command *p,u16 *written) {
    p->out[0]=0x35;p->out[1]=(u8)((u8)p->field_04<<3);return size(written,2);
}
/*0416577c..041657b2*/
u32 gx9_io_emit_a0(const struct command *p,u16 *written) {
    p->out[0]=(u8)(0xa0u|((u8)p->field_0c<<1));
    p->out[1]=(u8)p->field_04;value_bytes(p->out+2,p->field_08);return size(written,6);
}
/*041657b2..041657ba. Native R0 remains the destination pointer here.*/
u32 gx9_io_emit_01(u8 *out,u16 *written) {out[0]=1;*written=1;return (u32)out;}
/*041657ba..041657dc*/
u32 gx9_io_emit_04(const struct command *p,u16 *written) {
    p->out[0]=4;if (!p->field_04)p->out[0]=5;else if(p->field_04==1u)p->out[0]=7;
    return size(written,1);
}
/*041657dc..041657fe*/
u32 gx9_io_emit_25(const struct command *p,u16 *written) {
    p->out[0]=0x25;if(p->field_04==1u)p->out[0]=0x27;
    p->out[1]=(u8)((u8)p->field_08<<3);return size(written,2);
}
/*041657fe..04165818*/
u32 gx9_io_emit_20(const struct command *p,u16 *written) {
    p->out[0]=(u8)(0x20u|((u8)p->field_04<<1));
    p->out[1]=(u8)((u8)p->field_08-1u);return size(written,2);
}
/*04165818..04165852*/
u32 gx9_io_emit_28(const struct command *p,u16 *written) {
    u8 code=(u8)(((u8)p->field_0c<<4)|((u8)p->field_08<<2));code|=0x28u;
    p->out[0]=code;
    if(!p->field_04)p->out[0]=(u8)(code|1u);else if(p->field_04==1u)p->out[0]=(u8)(code|3u);
    p->out[1]=(u8)p->field_10;return size(written,2);
}
/*04165852..04165882: assign a32-bit immediate to a sequencer register.*/
u32 gx9_io_emit_bc(const struct command *p,u16 *written) {
    p->out[0]=0xbc;p->out[1]=(u8)p->field_04;
    value_bytes(p->out+2,p->field_08);return size(written,6);
}
/*04165882..0416588c*/
u32 gx9_io_emit_18(u8 *out,u16 *written) {out[0]=0x18;return size(written,1);}
/*0416588c..04165896*/
u32 gx9_io_emit_12(u8 *out,u16 *written) {out[0]=0x12;return size(written,1);}
/*04165896..041658aa*/
u32 gx9_io_emit_34(const struct command *p,u16 *written) {
    p->out[0]=0x34;p->out[1]=(u8)((u8)p->field_04<<3);return size(written,2);
}
/*041658cc..041658ee, including shared BX LR at041658a8.*/
u32 gx9_io_emit_08(const struct command *p,u16 *written) {
    p->out[0]=8;if(!p->field_04)p->out[0]=9;else if(p->field_04==1u)p->out[0]=11;
    return size(written,1);
}
/*041658ee..04165910, including shared BX LR.*/
u32 gx9_io_emit_29(const struct command *p,u16 *written) {
    p->out[0]=0x29;if(p->field_04==1u)p->out[0]=0x2b;
    p->out[1]=(u8)((u8)p->field_08<<3);return size(written,2);
}
/*04165910..0416591a, including shared BX LR.*/
u32 gx9_io_emit_0c(u8 *out,u16 *written) {out[0]=0x0c;return size(written,1);}
/*0416591a..04165934, including shared BX LR.*/
u32 gx9_io_emit_36(const struct command *p,u16 *written) {
    p->out[0]=0x36;p->out[1]=(u8)(((p->field_04&255u)<<3)|(((p->field_04>>8)&255u)<<1));
    return size(written,2);
}
/*04165934..04165962, including shared BX LR.*/
u32 gx9_io_emit_30(const struct command *p,u16 *written) {
    p->out[0]=0x30;
    if(p->field_08==1u)p->out[0]=0x32;else if(p->field_08==2u)p->out[0]=0x31;
    p->out[1]=(u8)((u8)p->field_04<<3);return size(written,2);
}
/*04165962..0416596c, including shared BX LR.*/
u32 gx9_io_emit_13(u8 *out,u16 *written) {out[0]=0x13;return size(written,1);}

/*040dfc48..040dfd14, with shared epilogue040dfb4e. Construct a native read
 * program. Actual producer callers pass the receive peripheral address as
 * source and mailbox/dummy storage as destination. Tokens07/0b/13 keep their
 * numerical names: this source does not invent the hardware interpreter.
 */
u32 gx9_io_build_read_program(u32 source,u32 destination,u8 *program,u16 *used,
        u32 control,u32 *cached_control) {
    u16 n=0;struct command p={0,1,control,0,0};u32 result;
    if (*cached_control!=control) {
        p.out=program+*used;(void)gx9_io_emit_bc(&p,&n);*used=(u16)(*used+n);
    }
    *cached_control=control;
    p.out=program+*used;p.field_04=0;p.field_08=source;
    (void)gx9_io_emit_bc(&p,&n);*used=(u16)(*used+n);
    p.out=program+*used;p.field_04=2;p.field_08=destination;
    (void)gx9_io_emit_bc(&p,&n);*used=(u16)(*used+n);
    p.out=program+*used;p.field_04=1;
    (void)gx9_io_emit_04(&p,&n);*used=(u16)(*used+n);
    p.out=program+*used;
    (void)gx9_io_emit_08(&p,&n);*used=(u16)(*used+n);
    (void)gx9_io_emit_13(program+*used,&n);
    result=(u32)*used+n;*used=(u16)result;return result;
}
