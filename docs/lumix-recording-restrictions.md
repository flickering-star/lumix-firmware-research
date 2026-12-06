# Recording-restriction investigation

The owner requested removal of firmware locks, including the 30-minute
recording limit, after the exFAT import repair and GM1 language unlock.
An optional duration overlay is now implemented for the two reviewed models;
updated desktop test packages are being prepared. Physical long recordings
are not yet validated.

Initial static inspection finds corresponding 1,799-second clamps in both
models. These are stronger leads than searching for the number 1,800 alone:
the original code calls a model-specific policy predicate, compares a
calculated duration with 1,799, and replaces the duration only when that
predicate returns 1.

| Model | Predicate called | One conditional clamp | Original return frame |
| --- | --- | --- | --- |
| GM5 researched factory build | `4019016f` | `7bd592a5..7bd592b8` | F0/28 |
| GM1 researched build | `401b0147` | `7bd5498c..7bd549a2` | F0/28 |

The GM5 predicate calls `40359588`, which consults the native regional/model
getters and a further condition. Seven direct secondary-code callers of
`4019016f` are located at `7bcefe81`, `7bcf0268`, `7bcf0356`, `7bcf16a8`,
`7bd592a5`, `7bd5d0c0`, and `7bd5d764`. Their complete behavior and settings
inputs still need to be mapped. The GM1 predicate has an additional branch;
its exact semantics must be tested independently.

[The original-predicate probe](../tools/lumix_recording_policy_probe.py) now
passes 204 cases and 7,553 native instructions: 68 GM1 cases and 136 GM5
cases. No predicate is replaced. The inputs cover the native region codes
`100..120`, the `15` alias, both configuration-word values 0/1 and both GM5
mode-word values 0/1. The original getters normalize `11d→100` and `15→109`.

With the tested configuration word zero, both predicates return 1. With it
set to 1, GM1 still limits regions `102/108/109/111/113` plus `105`; GM5
limits the first five only when its additional mode word is 1. Input locations
are GM1 `70019580`/`7000d864` and GM5 `702ffd38`/`7bfb0330`/`7bfb032e`.
These are declared diagnostic inputs, not observations of a connected camera
or proof of how startup initializes them. The complete truth tables and exact
image hashes are retained with the native receipt.

An unrelated-looking main-program family also contains 1,799 and frame-rate
multiples such as 53,970 and 107,940. GM1 entry `40220955` and GM5 entry
`4020a0c1` compare different mode-dependent frame counts. These may concern
time-lapse movie creation rather than ordinary recording. They must not be
patched merely because their constants resemble a recording limit.

The overlay replaces only the first four bytes of the wrapper with
`clr D0; ret [],4`. It makes this dedicated policy return false through its
original ABI. The lower-level region getters, settings, encoder, filesystem,
capacity code and all thermal code remain byte-identical. Language unlock is
a separate existing patch and does not change the camera's region.

[The boundary probe](../tools/lumix_recording_limit_probe.py) passes36 native
stages/472 cases and10,959 instructions across both original and patched
images. It covers the full region/configuration truth tables, duration inputs
0/1/1798/1799/1800/3599/36000/INT_MAX, the original card-capacity minimum and
the recording counter clamp. A capacity of1,000 still wins after the patch;
inputs above1,799 are preserved only when the capacity allows them.

Further inspection corrects the initial interpretation of
GM5`7bd5d764`/GM1`7bd58ead`: this fragment clamps a recording counter before
continuing; it does not itself stop recording. The separate
GM5`7bd5d0c0`/GM1`7bd58809` consumer chooses a stop reason. The native controls
do not claim to run the entire recording job or its stop handler.

Additional mode predicates at GM5`7bcf635a` and`7bcf6380` inspect explicit
recording-format IDs rather than the region. Their callers also constrain
durations or select messages. They are preserved: their relationship to
container/file-size limits needs further mapping. The separate main-program
time-lapse-looking family above is preserved too.

## Separate format-dependent duration cap

The original secondary has another duration selector that operates after the
regional policy has already been disabled. GM1 entry`7bd53193` selects the
base constant1,799 for format IDs40..80; GM5 entry`7bd57a07` does so for107..359.
Other IDs use the existing47,000 fallback. Native rate conversion then scales
that base. These numeric IDs have not been assigned physical menu labels or
observed on a connected camera in this investigation.

The new optional overlay changes just the lower-bound conditional branch from
`blt` to`bra`, selecting the original longer fallback. The edits are
GM1`7bd53196:c0→ca` and GM5`7bd57a0a:c0→ca`. No new maximum, executable code,
recording buffer or memory allocation is introduced. The old regional-only
four-byte patch remains a distinct retained version; it does not remove this
second selector. The separate format-classification predicates remain intact.

[The arithmetic probe](../tools/lumix_recording_format_probe.py) compares four
unchanged native helper bodies per model against a compiled
[manual C transcription](../research/recording-policy/recording_duration.c).
Four native executions cover49,536 original/modified cases: format IDs0..512
plus signed-boundary inputs, rate IDs0..9 plus invalid values, and both timing
variants. Every rate, duration, scale and encoded result agrees. The largest
tested encoded value is4,230,432,000, which fits unsigned32-bit storage but
exceeds signed32-bit range. This arithmetic result alone was insufficient to
validate its downstream use.

[The consumer probe](../tools/lumix_recording_consumer_probe.py) therefore runs
the actual original setup/publication block for144 cases, carrying its real
computed limit unchanged into the original recording-counter comparison.
It checks528 first/before/equal/after counter inputs across672 native stages.
Both models use an unsigned comparison in that consumer, including limits
above INT_MAX. Out-of-group formats retain the native`ffffffff` allowance.
The original setup globals, format predicates and limit stores execute; no
computed limit or successful firmware return is fabricated.

These controls establish arithmetic, publication and that consumer's branch.
They do not run the full recording job, encoder/muxer, file segmentation,
sensor timing or physical camera. The47,000 value is the original fallback
constant, not a promise of a particular recording duration or unlimited video.
The separate controller at`7bd5d0b1` uses a different counter/limit pair;
these tests must not be described as executing that whole controller too.
See [the exact evidence](../evidence/lumix-recording-format-patch.json).

Development app0.2.1 exposes both reviewed edits as an independent
**experimental** option for language or LUT packages. Every changed main and
secondary component has its own exact target hash. Stock restore always
reinstates both original checks. App0.2.0 contains the regional-only variant.
Removing the regional duration policy does not establish unlimited recording,
automatic file splitting, thermal behavior or a universal absence of other
mode-dependent restrictions. Those require format-specific camera testing.
