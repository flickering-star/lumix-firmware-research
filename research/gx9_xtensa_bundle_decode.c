/* Authored multi-slot CLI for unchanged GNU Xtensa ISA tables.
 * Every accepted instruction must re-encode exactly, including every slot
 * and implicit operand field. This program never executes target code. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "xtensa-isa.h"

int main(void) {
    if (getenv("XTENSA_GNU_CONFIG")) {
        fputs("External Xtensa configuration is not allowed\n",stderr); return 2;
    }
    xtensa_isa isa=xtensa_isa_init(NULL,NULL);
    if (!isa) { fputs("Cannot initialize linked original ISA\n",stderr); return 2; }
    xtensa_insnbuf instruction=xtensa_insnbuf_alloc(isa),slot=xtensa_insnbuf_alloc(isa);
    xtensa_insnbuf encoded=xtensa_insnbuf_alloc(isa),encoded_slot=xtensa_insnbuf_alloc(isa);
    char line[512],hex[257]; unsigned int pc;
    while (fgets(line,sizeof(line),stdin)) {
        if (sscanf(line,"%x %256s",&pc,hex)!=2) return 3;
        size_t n=strlen(hex)/2; unsigned char raw[128]={0};
        if (!n || n>sizeof(raw) || strlen(hex)!=2*n) return 3;
        for (size_t i=0;i<n;i++) {
            unsigned int b;
            if (sscanf(hex+2*i,"%2x",&b)!=1) return 3;
            raw[i]=(unsigned char)b;
        }
        int length=xtensa_isa_length_from_chars(isa,raw);
        if (length<=0 || length>(int)n) {
            printf("{\"address\":%u,\"decode_error\":true,\"reason\":\"undefined_or_incomplete_length\",\"reported_length\":%d}\n",pc,length); continue;
        }
        xtensa_insnbuf_from_chars(isa,instruction,raw,(int)n);
        xtensa_format format=xtensa_format_decode(isa,instruction);
        if (format==XTENSA_UNDEFINED) {
            printf("{\"address\":%u,\"decode_error\":true,\"reason\":\"undefined_format\",\"length\":%d}\n",pc,length); continue;
        }
        int count=xtensa_format_num_slots(isa,format),valid=count>0;
        memset(encoded,0,xtensa_insnbuf_size(isa)*sizeof(*encoded));
        valid=valid && xtensa_format_encode(isa,format,encoded)==0;
        for (int s=0;valid && s<count;s++) {
            valid=xtensa_format_get_slot(isa,format,s,instruction,slot)==0;
            xtensa_opcode opcode=valid?xtensa_opcode_decode(isa,format,s,slot):XTENSA_UNDEFINED;
            valid=valid && opcode!=XTENSA_UNDEFINED;
            memset(encoded_slot,0,xtensa_insnbuf_size(isa)*sizeof(*encoded_slot));
            valid=valid && xtensa_opcode_encode(isa,format,s,encoded_slot,opcode)==0;
            for (int i=0;valid && i<xtensa_opcode_num_operands(isa,opcode);i++) {
                uint32 value;
                valid=xtensa_operand_get_field(isa,opcode,i,format,s,slot,&value)==0
                    && xtensa_operand_set_field(isa,opcode,i,format,s,encoded_slot,value)==0;
            }
            valid=valid && xtensa_format_set_slot(isa,format,s,encoded,encoded_slot)==0;
        }
        unsigned char regenerated[128]={0};
        if (valid) xtensa_insnbuf_to_chars(isa,encoded,regenerated,length);
        if (!valid || memcmp(raw,regenerated,length)!=0) {
            printf("{\"address\":%u,\"decode_error\":true,\"reason\":\"exact_whole_instruction_roundtrip_failed\",\"format\":\"%s\",\"length\":%d,\"slot_count\":%d}\n",pc,xtensa_format_name(isa,format),length,count); continue;
        }
        printf("{\"address\":%u,\"length\":%d,\"format\":\"%s\",\"slot_count\":%d,\"slots\":[",pc,length,xtensa_format_name(isa,format),count);
        for (int s=0;s<count;s++) {
            if (xtensa_format_get_slot(isa,format,s,instruction,slot)!=0) return 4;
            xtensa_opcode opcode=xtensa_opcode_decode(isa,format,s,slot);
            printf("%s{\"slot\":%d,\"opcode\":\"%s\",\"operands\":[",s?",":"",s,xtensa_opcode_name(isa,opcode));
            int comma=0;
            for (int i=0;i<xtensa_opcode_num_operands(isa,opcode);i++) {
                if (!xtensa_operand_is_visible(isa,opcode,i)) continue;
                uint32 value;
                if (xtensa_operand_get_field(isa,opcode,i,format,s,slot,&value)!=0
                    || xtensa_operand_decode(isa,opcode,i,&value)!=0) return 4;
                int relative=xtensa_operand_is_PCrelative(isa,opcode,i);
                if (relative && xtensa_operand_undo_reloc(isa,opcode,i,&value,pc)!=0) return 4;
                int reg=xtensa_operand_is_register(isa,opcode,i);
                printf("%s{\"name\":\"%s\",\"value\":%u,\"register\":%s,\"PC_relative\":%s,\"inout\":\"%c\"",
                    comma?",":"",xtensa_operand_name(isa,opcode,i),value,reg?"true":"false",relative?"true":"false",xtensa_operand_inout(isa,opcode,i));
                if (reg) printf(",\"register_file\":\"%s\",\"register_count\":%d",xtensa_regfile_name(isa,xtensa_operand_regfile(isa,opcode,i)),xtensa_operand_num_regs(isa,opcode,i));
                putchar('}');comma=1;
            }
            printf("]}");
        }
        puts("]}");
    }
    xtensa_insnbuf_free(isa,instruction);xtensa_insnbuf_free(isa,slot);
    xtensa_insnbuf_free(isa,encoded);xtensa_insnbuf_free(isa,encoded_slot);xtensa_isa_free(isa);
    return 0;
}
