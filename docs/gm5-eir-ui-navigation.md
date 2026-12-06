# Real Photo Style navigation and the missed EIR editor route

The UI-only physical comparison selects EIR successfully in both menus. The
owner reports that other adjustments work, while the extra row shows stock
Monochrome options with no effect. Quick Menu still lacks a caption.
The connected-LUT build restarts on selection; its processing hooks and raw
style metadata differ from this working selection path. See the
[camera record](gm5-eir-camera-test.md).

## Actual key-to-processing comparison

`tools/gm5_eir_parent_selection.py` starts at a retained native Standard state.
Original key3 selects the preceding enabled style7; key4 selects style1.
The actual bound callback calls the stock parent handler, list navigation and
whole apply function. Full native publication, consumer, curve and descriptor
then return in the same execution. No host style7, calibration or pending mask
is supplied.

| Build | Native UI choice from key3 | Published selected/effective bytes | Descriptor style |
| --- | --- | --- | --- |
| Connected LUT | 7 | 7/7 | 7 |
| UI-only | 7 | 0/0 | 0 |

Both builds retain style1 end to end for key4. All four cases pass in
`work/gm5-eir-parent-selection-2/summary.json`; its focused regression passes
in3.649seconds. This verifies the metadata divergence, not the physical restart
cause. Preview/capture job workers, LUT execution and LCD rendering are beyond
this comparison. Alternative executable images are explicit unit inputs at an
initialized Standard boundary, not a cold boot of each build.

In this native baseline, the ordinary fifth option is0. The five custom Q12
values are `(0,0,4096,4096,4096)`, followed by tag `e1c1`; the fifth coefficient
is within its supported range. These are native model outputs, not a fresh
read of the camera. They do not exclude a physical value/parsing problem.

## Reproduced missing activation

The old editor tests entered original `400d6441` directly with parameter4.
That initializes the custom editor correctly but omits ordinary navigation
between parameter rows. Actual key6 entry first opens parameter0, then visits
`0,1,3,2,4`. The original child handler `400d6151` writes later row selections
directly; it does not call `400d6441` again. The old hook therefore leaves the
editor inactive on reaching4. Direct key5 entry from the parent reaches4
through `400d6441` and activates it. The two routes were not equivalent.

This behavior is retained in
`work/gm5-eir-parameter-navigation-exploration-1/` and independently repeated
as the original-build negative control in the maintained proof below. It
reproduces the missed activation at CPU level, not the entire physical screen.

## Separate offline correction

`research/gm5_eir_calibration_route.S` adds98bytes/26instructions in a separately
checked erased4KiB slot at `406f7000`. Two complete original getter CALLs at
`400d6210` and `400d62b3` are redirected with their existing `[d2],4` convention.
The wrapper activates the editor only for parameter4, selected EIR7, native
screen1004 and inactive editor state. It initializes/backs up calibration,
selects its first numeric field and calls the original value getter.

The getter returns through MDR with RETF. Nested calls in the new wrapper
would replace that fast-return address, so the wrapper returns through its
original saved caller frame with RET. Complete callback-return controls check
this convention. The UI-only secondary, existing UI code, other parameters,
language/policy patch and installed version bytes are retained. This overlay
does not reconnect the LUT processing path.

`tools/gm5_eir_calibration_route.py` builds the overlay and passes nine cases /
**44 native stages** in `work/gm5-eir-calibration-route-3/summary.json`:

* The original forward route reaches4 with editor inactive.
* The corrected route reaches4 with editor active, moves to the second custom
  field, adjusts it by16Q12 units and cancels back to the exact saved record.
* Direct EIR entry still activates the editor.
* Standard, Vivid and Monochrome retain their native row order and calibration.
  All ordinary RAM matches their original controls outside the declared1KiB
  caller-stack scratch containing different saved return PCs.

All stages check caller registers/stack, ROM-write protection, selected style
and actual record state. No host row ID, active-editor flag, expected return
or pixel is supplied. SystemIC, serial execution and retained native startup
inputs keep their existing model limits. The first proof attempts had verifier
expectations wrong for stock wraparound and native cancel's reset to row0;
their original executions are retained separately. They are not firmware faults.

The focused route regression passes in37.246seconds at
`work/gm5-eir-calibration-route-tests-1.log`. The latest full repository run
predates these two selection/route tests:266tests passed, with the later matrix,
selection and route groups passing separately. No emulator backend or existing
fixture was changed by the new overlay/control tools.

```sh
work/arm-emulator-venv/bin/python tools/gm5_eir_parent_selection.py \
  --out work/gm5-eir-parent-selection-new
work/arm-emulator-venv/bin/python tools/gm5_eir_calibration_route.py \
  --out work/gm5-eir-calibration-route-new
```

The correction is an offline executable overlay. No update package or card
copy has been prepared for it. Physical editor appearance, complete LCD output,
the Quick Menu caption and the connected-LUT restart remain unverified or
unresolved.
