# Which edit fixes the value, and which fixes the output?

<a name="which-edit-fixed-what-the-operator-saw"></a>

A program can print the expected text after reading the wrong number, or print the wrong text after reading the right number. This lab checks both the binary64 value passed to the formatting call and the complete terminal transcript. It runs the compiled programs on Linux and in an x86-64 QEMU guest running QNX OS 8.

Start with a reviewed C11 project. The tool does not run arbitrary build scripts. The terminal tool recognizes direct standard `strtod` calls and standalone `printf("prefix%f\n", x)` or `printf("prefix%g\n", x)` statements with one `double` and an optional literal prefix of up to 64 characters. The [format rule](../../portlab/console.py) allows ASCII letters, digits, spaces, colons, underscores, periods, and hyphens in that prefix. Use the C locale, finite binary64 values, round-to-nearest with ties to even, and masked floating-point traps. The caller must ignore the formatting call’s return value and floating-point flags. The helper leaves the native call in place outside its format profile. This mode makes **no** promise about repeated native calls having identical side effects. See [the single-call API](../cformat/profiles/DECIMAL15.md).

## 1. Prepare a real parser

Use Linux, Python 3.11 or later, Clang 17, C development headers and writable Linux storage. Work from the source root. Download the [YAJL 2.1.0 source archive](https://codeload.github.com/lloyd/yajl/tar.gz/refs/tags/2.1.0) and verify its SHA-256 digest against [projects.py](projects.py). The exercise uses the original upstream `test/parsing/yajl_test.c` diagnostic CLI. The formatter in `json_reformat` forwards raw tokens and would not exercise this conversion. No source is fetched by these commands.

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

Inspect the preview. PVE finds two possible readers and one formatting call in the source. The input contract supplies no edit locations. Clang’s abstract syntax tree (AST) identifies both readers. The AST match alone cannot tell you which one the CLI uses on these inputs.

Each reader can keep the native conversion or use the exact method. The formatting call has three options. It can keep the native formatter, use the general decimal formatter or use the compact six-digit implementation. Together these choices yield **2 × 2 × 3 = 12 candidates**.

For the optional second project, finish the YAJL exercise first. The Jansson setup also requires Python’s `tarfile` data filter. Start again with a fresh `T` and replace `yajl` with `jansson` in both setup commands. Use the [Jansson 2.14 archive and its own digest](../jansson/README.md) in place of the YAJL archive and use seed `2151101`. This exercises an interactive program with a different output grammar.

## 2. Review the contract before execution

The build file lists all source files, ordered C11/O2 compiler arguments, link order and optional libm. Keep it beside the source directory. For your own program, use the same project schema. Supply the expected behavior and let PVE choose the edits.

- **Valid inputs** run in one process. For each line, provide the exact `stdout` fragment and at least one expected binary64 word in display order. Include any final prompt in `tail`. Both builds must exit with status zero and print the expected output. The ordinary build must leave `stderr` empty. The traced build may write only `@pve6` records there.
- **Negative controls** run separately. Specify `input`, `stdout`, `stderr` and `exit` for each case. Both builds must match that response exactly. Choose inputs that fail before the first traced display call. The YAJL diagnostic reports malformed JSON on `stderr` but can still exit with status zero.

Run the program with no arguments or with `-m`. Review each case file against these limits.

- Include **1–128 valid inputs** and **1–16 negative controls** per file.
- Each input must be a distinct, nonempty string on one line with no NUL characters. Keep the serialized contract within **90,000 bytes**.
- For each negative control, supply nonempty `stderr` and an integer exit status from 0 to 125.
- For each expected value in `words`, use exactly 16 lowercase hexadecimal digits representing a finite binary64 number.
- PVE checks the search size separately. If the source offers more than **128 combinations** of edits, the search stops before execution.

This workflow excludes interactive shells, arbitrary format strings and timing studies. See the [linked-target lab](../linked-build.md) for the supported Make and CMake example.

## 3. Select without touching the source

Activate QNX SDP 8 for `qcc -Vgcc_ntox86_64`. You need `qemu-img`, `qemu-system-x86_64`, your own authorized QNX OS 8 x86-64 raw disk and the same exclusive guest lock as other local PVE runs. The local disk path must contain no commas. Check the [guest identity, transfer device and working directories](../calendar-lab.md#guest-compatibility) before starting QEMU. In the same Bash session, enter absolute paths for the disk and lock file. Use an existing parent directory for the lock outside the project tree. Review all source files and both case contracts before granting execution. Keep the outputs on a native Linux filesystem. Each guest uses a temporary overlay and no network interface.

~~~sh
read -r -p "QNX raw disk path: " DISK
read -r -p "Shared guest lock file path: " LOCK
python3 -B -m portlab.console select --build "$T/app/build.json" \
  --data "$T/cases/select.json" --out "$T/search" --disk "$DISK" \
  --lock "$LOCK" --objective code --execute-reviewed
~~~

For a host-only rehearsal, add `--host-only` and use a fresh output directory. Keep the SDK environment and all required arguments, including `--disk`, `--lock` and `--execute-reviewed`. PVE builds for both systems and runs only the Linux binaries.

**Check the status before continuing.** For `portlab.console select`, `HOST_TEST`, `KEEP` and `PROPOSED` all return 0. `REVIEW` returns 13. The [discovery interface](../discovery.md#existing-cli-and-exit-codes) uses different exit codes.

| Status | What to do |
|---|---|
| `HOST_TEST` | PVE saved the Linux output without scoring it. No guest ran and no `review.json` was written. Run a full selection in a new directory. |
| `KEEP` | The original met the selection criteria. Leave it in place. |
| `REVIEW` | Inspect the reported problem. Delivery is blocked. |
| `PROPOSED` | Save the printed `review` digest separately. Inspect the patch before confirming it on fresh inputs. |

After a full selection, inspect `review.json` for the earliest wrong row, measured sizes and each rejected alternative. Patches use `aN.diff`. The `aN` programs produce the ordinary transcript. The `tN` builds also record the binary64 values passed to the display.

Candidates must meet the output, value and negative-control requirements on both platforms. The QNX executable file can be at most 1.5 times the original size.

PVE first favors the fewest changed call sites. The selected objective breaks ties.

- `--objective file` favors the smallest executable file.
- `--objective code` favors the smallest total size of allocated executable ELF sections, then the smallest file.

Stable enumeration order breaks any remaining tie.

A winning score alone cannot justify a proposal. The [controller](../../portlab/console.py) also requires a passing Linux baseline and a complete QNX baseline. It compares the winner with each variant that omits one selected edit. Each such variant must pass on Linux and show a failing row in a complete QNX capture. If a comparison is incomplete, inspect the evidence before repeating the run. Neither size measure establishes runtime, peak memory use or energy consumption.

## 4. Confirm, audit and return to the original

Proceed only after `PROPOSED`. Enter the 64-character `review` digest from selection. Use the separate confirmation data. The two sets must share neither input rows nor binary64 words.

~~~sh
read -r -p "Selection review SHA-256: " PIN
python3 -B -m portlab.console confirm --build "$T/app/build.json" \
  --selection "$T/search" --pin "$PIN" --data "$T/cases/confirm.json" \
  --out "$T/check" --disk "$DISK" --lock "$LOCK" --objective code --execute-reviewed
~~~

Confirmation repeats the comparison and requires the same winner. Continue only after `ACCEPT`. Save the new `review` digest from confirmation independently. Enter that digest below, keeping `PIN` unchanged. The `selection` and `export` fields identify different artifacts.

~~~sh
read -r -p "Confirmation review SHA-256: " CONFIRM_PIN
python3 -B -m portlab.console verify-delivery --selection "$T/search" \
  --selection-pin "$PIN" --record "$T/check" --pin "$CONFIRM_PIN"
~~~

Expect `OFFLINE_RECHECK`, `"delivery_intact": true` and `"approval_issued": false`. The verifier checks both locked reviews, disjoint input and binary64 sets, the selected candidate and every delivered source byte. It does not start a guest or issue a fresh approval. Reusing the first data, changing one reviewed file, passing the wrong pin or choosing an existing destination must stop the workflow.

On `ACCEPT`, keep `$T/check/delivery/source` with `$T/check/delivery/decision.json`. [Rebuild each platform in its own copy](../../CODELAB_EN.md#rebuild-without-changing-the-reviewed-files) and compare the resulting binary with its recorded digest. For the original, use a fresh copy of the original tree and the `a0` recipe. Compiling in the reviewed tree would add files to its inventory.

## What the two display methods do

The general method computes the full decimal coefficient with base-10⁹ limbs. The compact alternative specializes the six-digit contract. For fixed formatting it scales the exact binary magnitude to millionths before rounding once. For general formatting it rounds to six significant digits before choosing fixed or exponent notation. Both use integer arithmetic on the binary64 representation. [Compact implementation](../../qualification/console6.h) · [General implementation](../lua/extended/lua_decimal_format.h) · [Full codelab](../../CODELAB_EN.md)

---

[PVE](../../README.md) · [Back to step 4](../../CODELAB_EN.md#4-run-on-qnx-8) · [Support matrix](../../guide/support.md)
