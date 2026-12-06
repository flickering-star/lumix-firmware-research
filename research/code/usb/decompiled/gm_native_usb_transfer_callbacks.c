/* Five complete original GM5 transfer callback/request bodies, bound to
 * GM1 and GM1S by gm_usb_transfer_callback_source_map.py. Descriptive C only:
 * ordinary C arguments express native registers/stack fields, not a linked
 * native ABI. Imported job, RPC, cache and queue helpers remain opaque.
 * No execution equivalence or physical read/write completion is claimed.
 */
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
typedef uint32_t u32;
typedef int32_t s32;
#define HALF(a) (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))
#define PTR(a) ((void *)(uintptr_t)(a))
#define JOB_PRIORITY 11u
#define TRANSFER_QUEUE 18u
#define TRANSFER_MODULE 20u
#define READ_COMPLETION_EVENT 61742u
#define WRITE_COMPLETION_EVENT 61743u
#define READ_REQUEST_ID 46u
#define WRITE_REQUEST_ID 47u

/* The callbacks initialize ONLY five fields of their 36-byte stack request.
 * Do not turn unspecified bytes into zeroed/reserved protocol fields.
 * Field names describe offsets; their hardware meaning is not established.
 */
struct gm5_usb_transfer_request {
    u8 unspecified00[12];
    u32 field12;
    u32 field16;
    u32 field20;
    u8 unspecified24[4];
    u16 field28;
    u16 field30;
    u8 unspecified32[4];
};
_Static_assert(sizeof(struct gm5_usb_transfer_request)==36u,"native request size");
_Static_assert(offsetof(struct gm5_usb_transfer_request,field12)==12u,"field12");
_Static_assert(offsetof(struct gm5_usb_transfer_request,field28)==28u,"field28");
_Static_assert(offsetof(struct gm5_usb_transfer_request,field30)==30u,"field30");

extern u32 gm5_native_401903af(u32 priority,u32 flags,
    void (*callback)(const u32 *descriptor),const u32 *descriptor);
extern void gm5_native_7bd4e4ea(u32 flags);
extern s32 gm5_native_7bd4e343(u32 request_id,u32 request_bytes,void *context,
    const struct gm5_usb_transfer_request *request,u32 *output_status,
    u32 output_bytes,s32 signed_handle,u32 mask);
extern s32 gm5_native_403761d9(u32 queue,u16 sender,u16 module,void *envelope,
    u32 event,u32 flags,u32 payload);

/* 40378504..4037851f. Native A0=callback, A1=descriptor. The wrapper returns
 * ONE when the imported API returns ZERO; the status-event caller ignores it.
 * Preserve that inversion instead of silently treating a nonzero result as OK.
 */
u32 gm5_usb_transfer_schedule(void (*callback)(const u32 *),const u32 *descriptor)
{
    return gm5_native_401903af(JOB_PRIORITY,0x10000000u,callback,descriptor)==0u;
}

/* 401dc999..401dc9b9. Native D0=signed-halfword handle, D1=mask,
 * A0=request, A1=output pointer. The RPC output has four bytes; its request
 * ID is INTERNAL, not a USB wire opcode. Preserve the separate return status.
 */
s32 gm5_usb_transfer_read_request(s16 handle,u32 mask,
    const struct gm5_usb_transfer_request *request,u32 *output_status)
{
    return gm5_native_7bd4e343(READ_REQUEST_ID,36u,PTR(0x7be27fd0u),request,
        output_status,4u,(s32)handle,mask);
}

/* 401dc9b9..401dc9d9. Same ABI/size, distinct native request ID. */
s32 gm5_usb_transfer_write_request(s16 handle,u32 mask,
    const struct gm5_usb_transfer_request *request,u32 *output_status)
{
    return gm5_native_7bd4e343(WRITE_REQUEST_ID,36u,PTR(0x7be27fd0u),request,
        output_status,4u,(s32)handle,mask);
}

/* 4037851f..40378597. Native D0=descriptor, explicit MOVM[a2]/56-byte
 * subtraction, RET[a2],60. RPC request is SP+20; output status is SP+16.
 * Only a zero function return AND zero output status yield payload1.
 */
void gm5_usb_transfer_read_complete(const u32 *descriptor)
{
    struct gm5_usb_transfer_request request;
    u32 output_status=0u;
    gm5_native_7bd4e4ea(48u);
    request.field12=descriptor[3];
    request.field16=descriptor[2];
    request.field20=descriptor[1];
    request.field28=(u16)WORD(0x702fe75cu);
    request.field30=*(const u16 *)descriptor;
    s32 result=gm5_usb_transfer_read_request((s16)HALF(0x7be3e5ccu),
        0x00100000u,&request,&output_status);
    u32 success=result==0 && output_status==0u;
    (void)gm5_native_403761d9(TRANSFER_QUEUE,TRANSFER_QUEUE,TRANSFER_MODULE,
        PTR(0x702ff350u),READ_COMPLETION_EVENT,4u,success);
}

/* 40378597..4037860f. Same five initialized request fields, distinct mask,
 * RPC request and completion event. The queue-post result is ignored here.
 */
void gm5_usb_transfer_write_complete(const u32 *descriptor)
{
    struct gm5_usb_transfer_request request;
    u32 output_status=0u;
    gm5_native_7bd4e4ea(48u);
    request.field12=descriptor[3];
    request.field16=descriptor[2];
    request.field20=descriptor[1];
    request.field28=(u16)WORD(0x702fe75cu);
    request.field30=*(const u16 *)descriptor;
    s32 result=gm5_usb_transfer_write_request((s16)HALF(0x7be3e5ccu),
        0x01000000u,&request,&output_status);
    u32 success=result==0 && output_status==0u;
    (void)gm5_native_403761d9(TRANSFER_QUEUE,TRANSFER_QUEUE,TRANSFER_MODULE,
        PTR(0x702ff350u),WRITE_COMPLETION_EVENT,4u,success);
}
