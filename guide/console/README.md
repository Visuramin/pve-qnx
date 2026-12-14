# Which edit fixes the value, and which fixes the output?

<a name="which-edit-fixed-what-the-operator-saw"></a>

A program can read an incorrect binary64 value and still produce the expected output. It can also read the correct value and print it incorrectly. This lab checks both the exact binary64 word sent to a display and the complete terminal transcript. It compares **actual binaries** on Linux and QNX OS 8 in an x86-64 QEMU guest. Correcting both failures may require changes to numerical conversion and output formatting.

Use a reviewed C11 source project, not an arbitrary build script. The terminal tool recognizes direct standard `strtod` calls and standalone `printf("prefix%f\n", x)` or `printf("prefix%g\n", x)` statements with one double and a short literal prefix. Use a dot radix, finite binary64, round to nearest with ties to even and a program that does not observe the formatting call's floating-point flags. The helper leaves the native call in place outside its format profile. This mode makes **no** promise about repeated native calls having identical side effects. See [the single-call API](../cformat/profiles/DECIMAL15.md).

## 1. Prepare a real parser

Use Python 3.11+ with the tarfile data filter, Linux, Clang 17 and writable Linux storage. Work from the source root. Download the [YAJL 2.1.0 source archive](https://codeload.github.com/lloyd/yajl/tar.gz/refs/tags/2.1.0) and verify its SHA-256 digest against [projects.py](projects.py). The exercise uses the original upstream `test/parsing/yajl_test.c` diagnostic CLI. The formatter in `json_reformat` forwards raw tokens and would not exercise this conversion. No source is fetched by these commands.

In Bash, provide the archive path. Continue only if the SHA-256 matches `3fb73364a5a30efe615046d07e6db9d09fd2b41c763c5f7d3bfb121cd5c5ac5a`. Keep the [upstream notices](../../THIRD_PARTY.md) with the source.

~~~sh
read -r -p "YAJL 2.1.0 archive path: " YAJL_ARCHIVE
sha256sum "$YAJL_ARCHIVE"
~~~

~~~sh
T=$(mktemp -d)
python3 -B guide/console/projects.py yajl "$YAJL_ARCHIVE" "$T/app"
python3 -B guide/console/cases.py yajl "$T/cases" --seed 2150301
python3 -B -m portlab.console preview --build "$T/app/build.json"
~~~

Inspect the preview. Static analysis identifies two possible conversion calls, but an AST match alone does not establish which callback the CLI executes. There is one display operation. Choices for each reader are native and exact. The display can remain native, use the general decimal formatter or use the compact six-digit implementation. This yields 2 × 2 × 3 = 12 combinations. PVE finds these sites in the source. The input contract supplies no edit locations.

For the optional second project, finish the YAJL exercise first. Start again with a fresh `T` and replace `yajl` with `jansson` in both setup commands. Use the [Jansson 2.14 archive and its own digest](../jansson/README.md) in place of the YAJL archive and use seed `2151101`. This exercises an interactive program with a different output grammar.

## 2. Review the contract before execution

The build file declares a closed source inventory, ordered C11/O2 compiler arguments, link order and optional libm. Keep it beside the source directory. For your own program, use the same project schema. Supply the expected transcripts and leave the choice of edits to PVE. Every valid input is one line in a **single batch process**. Each row has an exact `stdout` fragment and an ordered list of binary64 words observed at supported display operations. Include any trailing prompt in `tail`. Use a separate negative entry per rejected input. Its fields are `input`, `stdout`, `stderr` and `exit`. This YAJL diagnostic reports malformed JSON through stderr and can return zero. Requiring only an exit code would miss the error.

Run the program with no arguments or with `-m`. Review each case file against these limits.

- Include **1–128 valid inputs** and **1–16 negative controls** per file.
- Each input must be a distinct, nonempty string on one line with no NUL characters. Keep the serialized contract within **90,000 bytes**.
- For each negative control, supply nonempty `stderr` and an integer exit status from 0 to 125.
- For each expected value in `words`, use exactly 16 lowercase hexadecimal digits representing a finite binary64 number.
- PVE checks the search size separately. If the source offers more than **128 combinations** of edits, the search stops before execution.

This workflow excludes interactive shells, arbitrary format strings and timing studies. See the [linked-target lab](../linked-build.md) for the supported Make and CMake example.

## 3. Select without touching the source

Use an activated QNX SDP 8 environment, QEMU tools, your own authorized QNX OS 8 x86-64 raw disk and the same exclusive guest lock as other local PVE runs. Check the [guest identity, transfer device and working directories](../calendar-lab.md#guest-compatibility) before starting QEMU. In the same Bash session, enter absolute paths for the disk and lock file. Use an existing parent directory for the lock outside the project tree. Review all source files and both case contracts before granting execution. Keep the outputs on a native Linux filesystem. Each guest uses a temporary overlay and no network interface.

~~~sh
read -r -p "QNX raw disk path: " DISK
read -r -p "Shared guest lock file path: " LOCK
python3 -B -m portlab.console select --build "$T/app/build.json" \
  --data "$T/cases/select.json" --out "$T/search" --disk "$DISK" \
  --lock "$LOCK" --objective code --execute-reviewed
~~~

For a host-only rehearsal, add `--host-only` and use a fresh output directory. Keep the SDK environment and all required arguments, including `--disk`, `--lock` and `--execute-reviewed`. PVE builds for both systems and runs only the Linux binaries.

**Read the status before continuing.** For `portlab.console select`, `HOST_TEST`, `KEEP` and `PROPOSED` all return 0. Only `PROPOSED` lets you continue to confirmation. `REVIEW` returns 13. The [discovery interface](../discovery.md#existing-cli-and-exit-codes) uses different exit codes.

| Status | What to do |
|---|---|
| `HOST_TEST` | Review the host rehearsal. No guest ran. Run a full selection before confirmation. |
| `KEEP` | The original met the selection criteria. Leave it in place. |
| `REVIEW` | Inspect the reported problem. Delivery is blocked. |
| `PROPOSED` | Save the printed `review` digest separately. Inspect the patch before confirming it on fresh inputs. |

Inspect `review.json` for the earliest wrong row, measured sizes and each rejected alternative. Patches use `aN.diff`. The `aN` programs produce the ordinary transcript. The `tN` builds also record the binary64 values passed to the display.

Only candidates matching both systems and every required error are eligible. The QNX executable must be at most 1.5 times the original file size. PVE ranks eligible candidates by the number of changed call sites, fewest first. `--objective file` then minimizes complete file bytes. `--objective code` instead minimizes the sum of allocated executable ELF section sizes, followed by file bytes. The last tie-break is stable enumeration order. These size measurements do not establish execution time, peak memory consumption, or energy use.

## 4. Confirm, audit and return to the original

Proceed only after `PROPOSED`. Enter the 64-character `review` digest from selection. Use the separate confirmation data. The two sets must share neither input rows nor binary64 words.

~~~sh
read -r -p "Selection review SHA-256: " PIN
python3 -B -m portlab.console confirm --build "$T/app/build.json" \
  --selection "$T/search" --pin "$PIN" --data "$T/cases/confirm.json" \
  --out "$T/check" --disk "$DISK" --lock "$LOCK" --objective code --execute-reviewed
~~~

Continue only after `ACCEPT`. Save the new `review` digest from confirmation independently. Enter that digest below, keeping `PIN` unchanged. The `selection` and `export` fields identify different artifacts.

~~~sh
read -r -p "Confirmation review SHA-256: " CONFIRM_PIN
python3 -B -m portlab.console verify-delivery --selection "$T/search" \
  --selection-pin "$PIN" --record "$T/check" --pin "$CONFIRM_PIN"
~~~

Expect `OFFLINE_RECHECK`, `"delivery_intact": true` and `"approval_issued": false`. The verifier checks both locked reviews, disjoint input and binary64 sets, the selected candidate and every delivered source byte. It does not start a guest or issue a fresh approval. Reusing the first data, changing one reviewed file, passing the wrong pin or choosing an existing destination must stop the workflow.

On ACCEPT, the measured files are under `$T/check/delivery/source`. Keep `delivery/decision.json` with them. Build the delivered files in a separate directory using the compiler argument arrays and link array stored under the winning key in `builds.json`. Run only reviewed recipes. The original path remains untouched. To revert, rebuild the original tree using the `a0` recipe. You do not need to apply a reverse patch to user files.

## What the two display methods do

The general method computes the full decimal coefficient with base-10⁹ limbs. The compact alternative specializes the six-digit contract. For fixed formatting it scales the exact binary magnitude to millionths before rounding once. For general formatting it rounds to six significant digits before choosing fixed or exponent notation. Both use integer arithmetic on the binary64 representation. [Compact implementation](../../qualification/console6.h) · [General implementation](../lua/extended/lua_decimal_format.h) · [Return to the codelab](../../CODELAB_EN.md)

---

[PVE](../../README.md) · [Back to step 4](../../CODELAB_EN.md#4-run-on-qnx-8) · [Support matrix](../../guide/support.md)
