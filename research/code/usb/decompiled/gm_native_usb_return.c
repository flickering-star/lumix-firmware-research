/* Original GM5 main-task acknowledgement/return-event chain, research C only.
 * The source mapper supplies independently bound GM1/GM1S C views. Original
 * register/stack ABIs remain in the inventory; these C prototypes describe
 * logic, not an installable native replacement or proved execution parity.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;
#define RETURN_QUEUE_ID 18u
#define RETURN_HEADER_SECOND 20u
struct usb_return_event {u16 halfword0,halfword2;u32 event,pointer,control;};
typedef char usb_return_event_size[sizeof(struct usb_return_event)==16?1:-1];
extern s32 gm5_native_7be063ce(s32 queue,struct usb_return_event *event);

/* 403761d9..403761fc. Native D0=queue,D1=halfword0,A1=halfword2,
 * A0=event buffer; entrySP+8=event,+12=control,+16=pointer. CALL frame0/4.
 * Native kernel post receives queue in D0 and event pointer in D1.
 */
s32 gm5_usb_return_event(u32 queue,u16 halfword0,u16 halfword2,
                         struct usb_return_event *buffer,u32 event,u32 control,u32 pointer) {
    buffer->halfword0=halfword0;buffer->halfword2=halfword2;
    buffer->event=event;buffer->control=control;buffer->pointer=pointer;
    return gm5_native_7be063ce((int16_t)queue,buffer);
}

/* 40362f0d..40362f6c. D0=reason,A0=retained message. The returned kernel
 * status passes through unchanged; no successful result is invented here.
 */
s32 gm5_usb_return_route(u32 reason,u32 message) {
    u32 event=0x0001406au;
    switch (reason) {
    case 7:event=0x00014050u;break;
    case 8:event=0x0001404fu;break;
    case 12:event=0x0001404eu;break;
    case 11:event=0x00014051u;break;
    case 18:event=0x00014046u;break;
    }
    return gm5_usb_return_event(RETURN_QUEUE_ID,RETURN_QUEUE_ID,RETURN_HEADER_SECOND,
        (void *)(uintptr_t)0x702fdaf4u,event,4u,message);
}

/* 4022b92c..4022b938. A0=message; route reason18, not queue18. */
s32 gm5_usb_return_main(u8 *message) {
    return gm5_usb_return_route(18u,(u32)(uintptr_t)message);
}

/* 40201047..40201057. Native D0=marker,D1=status,A0=message.
 * Neither this routine nor the preceding wrappers waits for a USB reply.
 */
s32 gm5_usb_ack_message(u8 marker,u8 status,u8 *message) {
    message[122]=marker;message[123]=status;
    return gm5_usb_return_main(message);
}
