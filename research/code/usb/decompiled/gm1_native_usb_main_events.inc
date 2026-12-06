/* Original GM1-only event bodies. Appended to the bound shared C view by
 * gm_usb_main_source_map.py. GM1 has17 normal hash cases and different urgent
 * result markers; these are not normalized into GM5's21-case implementation.
 */
extern void gm1_native_4025e238(u32,u32,void *,u32);
extern s32 gm1_usb_pool3_post_event(u16,u16,u16,u8,u32,u32,u32,s32);
extern void gm1_native_40217b0b(u32,u32);
extern void gm1_native_4020ace7(void);
extern void gm1_native_4020ac23(void);
extern void gm1_native_402262dc(void);
extern void gm1_native_40219aef(void *);
extern void gm1_native_40224f0c(u32);
extern u8 gm1_native_4020886d(void);
extern void gm1_native_4023d28d(void *);
extern void gm1_native_40224287(u32,u32);
extern u32 gm1_native_402239c7(void);
extern void gm1_native_4014eb70(u32,u32,u32);
extern void gm1_native_4014eaaa(u32,u32);
extern void gm1_native_4023d27f(struct gm_usb_event *);
extern void gm1_native_4023d263(struct gm_usb_event *);
extern void gm1_native_4023d271(struct gm_usb_event *);
extern void gm1_native_7bc781b2(u32,void *,const void *);
extern void gm1_native_4023d558(void *);
extern u32 gm1_native_400f8602(void);
extern void gm1_native_40229c71(u32,u32,const void *,u32,u32,u32,u32,u32,u32);
extern void gm1_native_4023d251(u32);
extern void gm1_native_4023d243(void);
extern void gm1_native_4023cf1e(void);
extern void gm1_native_4023cf77(void);
extern void gm1_native_40224263(u32);
extern void gm1_native_401fa471(void);

/* 4023caae..4023ce0a, [d2,d3,a2,a3]/52. Normal main-event dispatch. */
u32 gm1_usb_main_normal(struct gm_usb_event *event)
{
    u32 code=event->event;
    if (code<0x9201u || code>0x15035u ||
        !find_target(0x403fd5d0u,31u,code-0x9200u)) return 0;
    switch (code) {
    case 0x1501d:
    case 0x1501e: {
        gm1_native_4025e238(0x13000000u,0x1501du,PTR(event->payload),MEM32(0x70019534u));
        (void)gm1_usb_pool3_post_event(19,9,9,1,0x1501du,event->payload,0,-1);
        if (code==0x1501eu && MEM16(0x7001174eu)==1u) {
            MEM8(0x70101229u)=3;
            gm1_native_4020ace7();gm1_native_4020ac23();gm1_native_402262dc();
        }
        gm1_native_40217b0b(code==0x1501du?0x100u:0x200u,0);
        break;
    }
    case 0x9202: gm1_native_40219aef(PTR(event->payload)); break;
    case 0x9204: gm1_native_40224f0c(8); break;
    case 0x1500f:
        gm1_native_4025e238(0x13000000u,0x1500fu,0,MEM32(0x70019534u));
        (void)gm1_usb_pool3_post_event(19,9,9,1,0x1500fu,0,0,-1);
        MEM16(0x7001954au)=1;MEM8(0x70102d08u)=1;
        gm1_native_40224287(3,0);break;
    case 0x9201: {
        u8 *message=PTR(event->payload);
        u8 *value=message+12;
        if (*value!=20u || gm1_native_4020886d() || MEM8(0x7010a70cu)==*value)
            MEM16(0x7000d86cu)=0;
        MEM8(0x7010a70cu)=*value;
        message[122]=1;message[123]=0;
        gm1_native_4023d28d(message);
        u32 current=MEM8(0x7010a70cu);
        if (current==20u || current==21u) gm1_native_40224287(2,0);
        else if (gm1_native_402239c7()==1u)
            gm1_native_4014eb70(MEM8(0x7010a70cu),1,0);
        else gm1_native_4014eaaa(1,0);
        break;
    }
    case 0x9203: return 0x0f010000u;
    case 0x1501f:
    case 0x15034: {
        const u32 *input=PTR(event->payload);
        volatile u32 *output=PTR(0x7010497cu);
        for (u32 i=0;i<9u;++i) output[i]=input[i];
        return code==0x1501fu?0x0f010003u:0u;
    }
    case 0x15033:
        gm1_native_4023d27f(event);
        if (event->payload>>16) MEM32(0x70101858u)|=4u;
        else MEM32(0x70101858u)&=~4u;
        if (event->payload&0xffffu) MEM32(0x70101858u)|=32u;
        else MEM32(0x70101858u)&=~32u;
        gm1_native_402262dc();return 0x0f010005u;
    case 0x1502f: gm1_native_4023d263(event);return 0x0f010004u;
    case 0x15030: {
        u32 packet[3];
        gm1_native_7bc781b2(12,packet,PTR(event->payload));
        gm1_native_4023d558(PTR(event->payload));
        if ((u16)gm1_native_400f8602()==0x3066u || (u16)gm1_native_400f8602()==0x3067u) {
            gm1_native_40229c71(5,MEM8(0x70101aceu),packet,0,0,
                MEM8(0x70102cbcu),3,MEM32(0x70101700u),0);
            gm1_native_4023d251(1);
        } else gm1_native_4023d243();
        return 0x0f01000au;
    }
    case 0x15031: MEM32(0x70101854u)=event->payload;return 0x0f010008u;
    case 0x1502b: return 0x0f010007u;
    case 0x1502d: MEM8(0x7010185cu)=(u8)event->payload;return 0x0f010006u;
    case 0x15035: gm1_native_4023d271(event);return 0x0f01000bu;
    case 0x1502c: return 0x0f010009u;
    }
    return 0;
}

/* 4023ce0a..4023ce6d, [d2]/8. Urgent cases return fixed0f010001/2;
 * family+10 conditionally calls a child and retains its original event ID. */
u32 gm1_usb_main_urgent(struct gm_usb_event *event)
{
    u32 code=event->event;
    switch (code) {
    case 0x15003: case 0x15004: case 0x15005:
        gm1_native_4023cf1e();return 0x0f010001u;
    case 0x15000:
        gm1_native_4023cf77();gm1_native_40224263(8);return 0x0f010002u;
    case 0x15010:
        if (event->payload==5u) gm1_native_401fa471();
        break;
    }
    return code;
}
