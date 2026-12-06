/* GX9 1.4 operation registration reconstructed from original ARM code.
 * Sources: index0411e31a, admission0411e338, policy0411c6f2,
 * registration0411c760. Addresses denote camera data, never host pointers.
 * Requires the offline byte-addressed gx9_memory.c adapter.
 * This is a bounded software reconstruction, not rebuildable firmware or a
 * claim about device/IRQ completion. Runtime records and policy remain inputs.
 */
#include "gx9_memory.c"

enum {
    OPERATION_RECORDS = 0x05ecb4f8,
    OPERATION_STATE = 0x05ecb4c0,
    DEFERRED_FIFO = 0x0621a464,
    SELECTION_MODE = 0x05ec5f30,
    ADMISSION_STATE = 0x05ecb2c8,
    PRIORITY_LIMIT = 0x05ecb4c3,
    BUSY_FLAG_A = 0x06350115,
    BUSY_FLAG_B = 0x063508fc
};

uint32_t gx9_operation_index(struct memory *m, uint32_t operation)
{
    uint32_t index = 0;
    /* The original ff terminator restarts the search for operation zero.
     * Its original initialized table contains that fallback record. */
    for (;;) {
        uint32_t id = read_n(m, OPERATION_RECORDS + index * 20, 4);
        if (id == 255) {
            operation = 0;
            index = 0;
        } else if (id == operation) {
            return index;
        } else {
            ++index;
        }
    }
}

uint32_t gx9_operation_admit(struct memory *m, uint32_t operation)
{
    uint32_t index = (uint8_t)gx9_operation_index(m, operation);
    uint32_t mode = read_n(m, SELECTION_MODE, 4);
    if (operation == 6)
        return (mode == 1 || mode == 3 || mode == 4) ? 255 : index;
    if ((operation == 4 || operation == 1) && (mode == 1 || mode == 3))
        return 255;
    if (read_n(m, ADMISSION_STATE, 4) != 0) {
        if (read_n(m, PRIORITY_LIMIT, 1) == 1 &&
            gx9_operation_index(m, 0x38) < index)
            return 255;
    } else if (read_n(m, OPERATION_RECORDS + index * 20 + 16, 1) != 1) {
        return 255;
    }
    return index;
}

static unsigned use_priority_record(struct memory *m, uint32_t operation)
{
    static const uint8_t protected_operations[] = {
        6, 8, 7, 9, 0x15, 0x16, 0x1d, 0x1f, 0x20, 0x17, 0x21,
        0x22, 0x23, 0x25, 0x18, 0x32, 0x33, 0x34, 0x35, 0x42, 0x10
    };
    if ((read_n(m, BUSY_FLAG_A, 1) & 1) == 0 &&
        read_n(m, BUSY_FLAG_B, 1) == 0)
        return 1;
    for (size_t i = 0; i < sizeof protected_operations; ++i)
        if (operation == protected_operations[i])
            return 1;
    return 0;
}

uint32_t gx9_operation_register(struct memory *m, uint32_t operation,
                                uint32_t callback, uint32_t argument)
{
    if (!use_priority_record(m, operation)) {
        for (uint32_t slot = 0; slot < 10; ++slot) {
            uint32_t record = DEFERRED_FIFO + slot * 12;
            if (read_n(m, record, 4) == 0) {
                write_n(m, OPERATION_STATE, 1, 1);
                write_n(m, record, operation, 4);
                write_n(m, record + 4, callback, 4);
                write_n(m, record + 8, argument, 4);
                return 0;
            }
        }
    }
    uint32_t index = gx9_operation_admit(m, operation);
    if (index == 255)
        return 1;
    uint32_t record = OPERATION_RECORDS + index * 20;
    write_n(m, record + 4, 1, 4);
    write_n(m, record + 8, callback, 4);
    write_n(m, record + 12, argument, 4);
    return 0;
}
