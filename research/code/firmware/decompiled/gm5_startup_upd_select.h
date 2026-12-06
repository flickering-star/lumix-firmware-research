#ifndef GM5_STARTUP_UPD_SELECT_H
#define GM5_STARTUP_UPD_SELECT_H
#include <stdint.h>

/* Reviewed selection/request fragment7bda77c5..7bda7812. Query results are
 * inputs, not supplied filesystem successes. This excludes the original
 * wrapper's task shutdown, filename formatting, directory queries, update
 * job, LED/error loop and cleanup. Addresses are camera32-bit values.
 * Returns0 and leaves request unchanged when neither file was found. */
uint32_t gm5_startup_upd_select(uint32_t extended_found, uint32_t normal_found,
    uint32_t extended_path, uint32_t normal_path, uint8_t request[24]);
#endif
