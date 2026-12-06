# Original graphics driver reports TAKUMI GV210

The GM5's original ARM graphics query at `3faf6` returns vendor
`TAKUMI Corporation`, renderer `GV210` and API version `1.1`. Those values are
now verified by executing the original function in both native run and step
modes, rather than merely finding an isolated string. The function performs
no GPU register read.

This identifies the **software driver's reported renderer**, giving the
graphics-engine investigation a specific name. It does not verify the full
physical IP revision, SoC integration or all hardware features. It is also
not a specification of the entire Venus sensor/image-processing pipeline.

## Native evidence

| Official OpenVG query | Enum | Original returned pointer | String |
| --- | --- | --- | --- |
| `VG_VENDOR` | `2300` | `290b78` | `TAKUMI Corporation` |
| `VG_RENDERER` | `2301` | `290a09` | `GV210` |
| `VG_VERSION` | `2302` | `290a05` | `1.1` |
| `VG_EXTENSIONS` | `2303` | `290a04` | Empty string |

The enum values match the official
[OpenVG1.1 header](https://registry.khronos.org/OpenVG/api/1.1/openvg.h),
retained with its SHA256 under
`work/gm5-arm-renderer-identity-source-1/openvg.h`. The
[OpenVG registry](https://registry.khronos.org/OpenVG/) describes the scope of
that API specification and its headers. It does not document this renderer's
hardware command protocol.

`tools/gm5_arm_renderer_identity.py` pins the original installed ARM image and
executes seven query inputs in both modes: the four defined string queries,
zero, the next unsupported enum and all-ones. All14native executions return;
the unsupported values return NULL. Returned strings are read from the actual
ROM addresses produced by the CPU. No API result or hardware identity is
supplied by a hook.

Maintained proof: `work/gm5-arm-renderer-identity-1/summary.json`.
Regression: `work/gm5-arm-renderer-identity-tests-1.log`.

The initial textual string search looked for several public TAKUMI product
names and missed GV210. Following the vendor's actual native query exposed
the adjacent renderer/version strings. Earlier records stating that only a
vendor string was known describe their earlier evidence state.

## Specification search and remaining limits

TAKUMI's public
[product overview](https://www.takumi-corp.com/en/products/) describes licensed
graphics IP for embedded products. Its public
[GV580 page](https://www.takumi-corp.com/products/gv580/) lists RTL, libraries
and documentation among the deliverables for that different product. Neither
source establishes GV210's command encoding, access conditions or compatibility.

Searching the exact GV210 name with TAKUMI/OpenVG/driver terms did not locate a
matching public programming manual. The guessed vendor GV210 product URL was
unavailable. These search results do not prove that no manual exists, that
documentation requires an NDA, or that a document for GV200/GV300 is compatible.
No vendor contact has been made and no private documentation was obtained.

The next source search can target this reported renderer and matching driver
versions. Firmware analysis must still establish the meanings of its actual
queued commands, memory effects and fresh completion event before the original
drawing context and LCD path can finish.

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_renderer_identity.py \
  --out work/gm5-arm-renderer-identity-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_arm_renderer_identity.py -v
```

The tool performs no camera, card or physical firmware operation.
