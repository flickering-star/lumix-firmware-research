/* Inserted into the existing shared coordinate family's require_xpan macro.
 * GM5's original effective-aspect getter chooses native0500 on flag bit0;
 * GM1 chooses it when a byte selector equals1. Keep that native preset even
 * while65:24 is selected. These state reads are the sole model difference.
 * The builder REPLACES the previous authored module in its existing envelope:
 * no extra runtime wrapper, old processing body, allocation or hook remains.
 */
        .macro scope_native_preset fallback
        /* MODEL_NATIVE_PRESET_TEST */
        mov 0x0500,d0
        /* MODEL_NATIVE_PRESET_BRANCH */ \fallback
        .endm
