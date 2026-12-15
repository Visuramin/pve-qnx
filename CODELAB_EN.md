# Can you trust a passing output test?

You are reviewing a change to a C program that prints JSON numbers. Its output matches the reference. Would you ship it?

You’ll learn to tell conversion errors from formatting errors, identify which calls need to change, and check a patch on inputs held back from selection.

Choose how far to go, or [explore other projects](#more-labs).

- **[Steps 1–2 · Replay](#1-compare-the-digits)** — Verify a recorded decision with a complete checkout and Python 3.11 or later. No SDK, extra packages, or network access required.
- **[Step 3 · Inspect](#3-inspect-a-c-file)** — Preview a C edit on x86-64 Linux with Bash, Clang 17, and C development headers. The preview does not run the application.
- **[Step 4 · Measure](#4-run-on-qnx-8)** — Add the reviewed YAJL archive, QEMU, and a licensed QNX environment to build and run on both systems.
- **[Step 5 · Trace a decision](#5-follow-a-value-into-another-process)** — Return to Python alone to follow a calculator value into a QNX receiver.

**For all five steps**, choose **Code → Download ZIP** at the repository root for this revision and extract it. If you use the [original measured ZIP](https://github.com/Visuramin/pve-qnx/archive/8f4e1018b127e29c58a09f319801f3b46e1f6678.zip), stop after step 4. It contains an earlier guide. Keep this page open. This checkout adds stricter checks on incomplete traces and a [separate controller regression](replay/regression.json). The original YAJL data remain intact. [Watch the offline controls](https://www.youtube.com/watch?v=EgylMB4dI-E&t=119s).

Open a terminal at the repository root, beside `workflow.py`. Use `python3` below, or `py -3` on Windows for the offline exercises. We ran the **YAJL 2.1.0 diagnostic program** (`yajl_test -m`) on the Linux host and in an x86-64 QEMU guest running QNX OS 8.0.0.

## 1. Compare the digits

Run the text-only view. Focus on **Input 2** in array 1.

~~~sh
python3 -B replay/check.py --row 1 --text-only
~~~

~~~text
Build                     Printed
a0 Original               -263466
a1 Reader only            -263467
a8 Display only           -263466
a9 Both edits             -263466
~~~

The expected text is `-263466`. **Write down which versions you would keep.** If the reader edit makes the digits wrong, would you discard it?

Now check what the program passed to the display. Each **binary64 word** shows the 64 bits of one value as 16 hexadecimal digits. A separate traced build recorded those bits. Its ordinary output had to match the uninstrumented build’s output exactly.

~~~sh
python3 -B replay/check.py --row 1
~~~

<details>
<summary>Check your answer</summary>

| Build | Printed / binary64 word |
| --- | ---: |
| a0 | -263466 · `c11014a9ffffffff` |
| a1 | -263467 · `c11014aa00000000` |
| a8 | -263466 · `c11014a9ffffffff` |
| a9 | -263466 · `c11014aa00000000` |

**Keep a9 among these four builds.** The reader edit alone (a1) exposes a formatting error. The display edit alone (a8) leaves the original value wrong. The two edits together fix both problems.

The two words represent adjacent binary64 values. At six significant digits, both can print as `-263466`.

</details>

### Inspect the same result in a browser

For an interactive view, run the command below. If `walkthrough.html` already exists, use a new `.html` filename after `--out`. Open the generated file in a browser with JavaScript enabled.

~~~sh
python3 -B replay/view.py --out walkthrough.html
~~~

1. Select **Original → array 1 → Second value → Show bits**.
2. Compare **Reader only**, **Display only** and **Both edits**. Which edit changes the word? Which combination restores the printed digits while keeping the correct word?
3. Return to **Original**, select **array 36** and choose **First value**. Predict what will change when you switch to **Display only**, then try it.

Each grid cell reports the combined result for both numbers in the array. The message below the table describes only the selected number.

If the controls are missing, open the generated file instead of the template in `replay/`. Without JavaScript, use the terminal commands for [array 1](#1-compare-the-digits) and `python3 -B replay/check.py --row 36`.

<details>
<summary>What changes in array 36?</summary>

Both original binary64 words are correct. The first number prints as `145763` instead of `145762`. **Display only** restores the expected digits and leaves both words unchanged. The cell changes from **T** to **✓**.

Array 1 showed how the right digits could hide a wrong value. Array 36 shows why the value check alone would also miss an error.

</details>

### Try a threshold

Would an application take the same branch for both values? Start `python3` (Windows users can run `py -3`) in the same directory and paste the block below into the Python prompt. Press Enter on a blank line to finish the loop. This exercise reads the saved QNX data directly, without importing PVE. The comparison is an example you can run locally.

~~~python
import json
import struct
from pathlib import Path

record = json.loads(Path("replay/confirm.json").read_text(encoding="utf-8"))
for build in ("a0", "a9"):
    sample = record["streams"]["qnx"][build]["sample"]
    row = record["measurements"][sample][0]
    value = struct.unpack(">d", bytes.fromhex(row[3]))[0]
    print(build, row[1], repr(value), value <= -263466.5)
~~~

<details>
<summary>Compare your result</summary>

~~~text
a0 -263466 -263466.49999999994 False
a9 -263466 -263466.5 True
~~~

Each row stores two printed strings followed by two hexadecimal words. Index `1` selects the second string, and index `3` selects its word. Decoding the word as a big-endian double exposes the difference. The comparison flips even though the strings match. This branch belongs to the exercise. The original YAJL program never tested this threshold.

</details>

Type `exit()` to return to the shell.

## 2. Decide which edits matter

Check all 12 combinations and the 17 source and license files bound to the recorded controller.

~~~sh
python3 -B replay/check.py --all --source
~~~

The table counts arrays in the same set of 48 confirmation inputs. For a check to pass, **both numbers** must match the reference. Compare the binary64 values first, then the printed text.

| QNX build | Values | Text | Both |
|---|---:|---:|---:|
| a0 · Original | 10 | 34 | 9 |
| a1 · Reader only | 48 | 28 | 28 |
| a8 · Display only | 10 | 40 | 10 |
| a9 · Both edits | 48 | 48 | 48 |

**Your turn.** In the original build, how many arrays passed the text check while hiding a value error? Starting from a9, how many arrays would fail if you removed each edit separately?

<details>
<summary>Work through the numbers</summary>

- **34 − 9 = 25** arrays passed the text check and failed the word check in a0.
- Remove the reader edit and a8 passes 10. **48 − 10 = 38** arrays fail.
- Remove the display edit and a1 passes 28. **48 − 28 = 20** arrays fail.

The two failure sets share **19 arrays**, so **38 + 20 − 19 = 39** distinct arrays fail at least one of these trials. The original failed at least one check on **39** arrays. The original and selected Linux builds each passed both checks on all 48. These counts apply only to this set of rounding cases.

</details>

**Try a new example.** In array 11, look at the second number. Which stage would you investigate? Then compare array 3.

~~~sh
python3 -B replay/check.py --row 11
python3 -B replay/check.py --row 3
~~~

<details>
<summary>See the two diagnoses</summary>

In array 11, the second number already has the expected word `4116b77a00000000`. The display prints `372191` instead of `372190`. Changing the reader alone cannot fix that digit.

Now check the first number. Its printed digits match, but its binary64 word is wrong. That explains the **×** in the grid for **Original**. The two checks fail on different numbers in the same array.

Array 3 has a different cause. The original word is `411d4eddffffffff` and the expected word is `411d4ede00000000`, exactly `480183.5`. At six significant digits that tie rounds to the even integer `480184`. The reader edit alone corrects this number from `480183`. The other arrays establish why the display edit also matters.

</details>

**Check error handling.** Predict the exit code for malformed input `[20,}`.

~~~sh
python3 -B replay/check.py --negative 1
~~~

The diagnostic writes a parse error to standard error and exits with **0**. Checking the exit code alone would miss the error. The replay checks both output streams and the exit code for eight variations of this malformed array. Each runs separately. The valid arrays run together in one process.

**Where does the reference come from?** The [offline checker](replay/check.py) uses rational arithmetic to reconstruct the nearest binary64 word, then decimal arithmetic to round the stored value for display. Linux is a second measured platform. The checker reconstructs and compares the digests of the recorded streams and verifies the decision. See the [record format and limits](replay/README.md), [selection](replay/select.json), [confirmation](replay/confirm.json) and [build records](replay/runs.json). A successful replay ends with `Offline check passed  |  a9  |  No guest started`. It cannot issue a new approval.

**If replay stops**, run `python3 --version` and confirm that the current directory contains `replay/confirm.json`. For a source digest mismatch, retry from a fresh extraction of the same commit. Keep local edits separate. If only the HTML export fails because the file already exists, use `--out walkthrough-2.html` with a fresh name.

## 3. Inspect a C file

In a Linux Bash shell at the repository root, inspect [a meter that reads millimeters](examples/reading/reading.c). This example checks one line of text. You need Python 3.11+, Clang 17 and C development headers. Check that `clang-17 --version` succeeds. PVE looks for the executable named `clang-17` on your `PATH`. Under WSL, use a native Linux directory for working files. Keep the same shell open for all of step 3.

**Before you preview the edit**, predict what happens at the upper limit. The meter accepts readings from −384.941 to +384.941 mm, including both endpoints. The sample pairs an input with its expected classification, binary64 word, character count and error code.

**In the preview JSON**, look for `"target_measurement": "UNMEASURED"` and `"approval_issued": false`. The final command checks the files.

~~~sh
WORK=$(mktemp -d)
python3 -B -m portlab.guide init examples/reading/reading.c \
  --sample "384.941 mm" "IN 40780f0e56041893 7 0" --out "$WORK/profile"
python3 -B -m portlab.guide preview --profile "$WORK/profile" --out "$WORK/plan"
cat "$WORK/plan/preview.patch"
python3 -B -m portlab.guide verify \
  --project examples/reading/reading.c --profile "$WORK/profile"
~~~

Expect `PLAN`. Locate this proposed change.

~~~diff
-    double value = strtod(line, &end);
+    double value = pve_exact(line, &end);
~~~

Check that `&end` stays in place so the meter can still inspect the unit suffix. The `verify` command should report `Original and snapshot match`.

**Stop at `PLAN`.** The ` mm` suffix prevents the numeric separation check needed for approval. That is why you see `Partial numeric coverage` even when the snapshot matches.

In a [separate recorded test of this reader](examples/reading/README.md), the original QNX build classified `384.941 mm` as `HIGH`. The adapted build returned `IN`, as required by the inclusive limit. Step 4 uses a different program.

### Inspect your own reader

Use a reviewed, standalone C11 file that reads one line from standard input. For multiple translation units, start with the [project importer](guide/import-project.md).

1. In the [step 3 commands](#3-inspect-a-c-file), replace `examples/reading/reading.c` in **both** `init` and `verify` with your file path. Quote paths containing spaces.
2. Replace the two arguments after `--sample` with one input and its exact expected output, omitting the final newline. The expected output comes from your application contract.
3. Run the block from the first line to create a fresh directory. Check `$WORK/profile/CONTRACT.md` and `$WORK/plan/plan.json` alongside the patch. If a step returns `REVIEW`, stop and read the reason before continuing.

A matching snapshot confirms file integrity. A preview cannot authorize an export.

### Read a rejection

A separate historical cJSON test tries a wider conversion. Run this command separately if your shell stops on a nonzero exit.

~~~sh
REVIEW_DIR=$(mktemp -d) && \
  python3 -B workflow.py overlay --try-wide --out "$REVIEW_DIR/rejected"
~~~

Expect `REVIEW | REJECT wide at cJSON`, exit status 2, and no `rejected` directory. This is the intended refusal in the older library workflow. The terminal lab below has its own decision codes.

## 4. Run on QNX 8

This path starts from the original diagnostic program. The tool compares source changes in temporary copies. A live run will execute reviewed C code on the host and in the guest.

### Prepare and preview

Use a native Linux working directory. The host exercises were checked with Ubuntu 24.04, Python 3.12.3, Clang 17.0.6 and C development headers. Use Python 3.11+ with the `tarfile` data filter available. Supply your own [YAJL 2.1.0 tag tarball](https://codeload.github.com/lloyd/yajl/tar.gz/refs/tags/2.1.0) and retain the [ISC notice](guide/console/YAJL-COPYING.txt). The lab links the upstream diagnostic and library C files directly with C11, `-O2` and libm.

Keep this Bash shell open. Run each `read` line separately and answer its prompt before pasting the next command. Start with the absolute path to the archive. After `sha256sum`, pause and compare the digest with the [pinned archive identity](THIRD_PARTY.md). Stop if it differs. The preparation tool refuses a different archive.

~~~sh
read -r -p "YAJL 2.1.0 archive path: " YAJL_ARCHIVE
sha256sum "$YAJL_ARCHIVE"
~~~

Continue only if the digest is `3fb73364a5a30efe615046d07e6db9d09fd2b41c763c5f7d3bfb121cd5c5ac5a`.

~~~sh
T=$(mktemp -d)
python3 -B guide/console/projects.py yajl "$YAJL_ARCHIVE" "$T/app"
python3 -B guide/console/cases.py yajl "$T/cases" --seed 2150301
python3 -B -m portlab.console preview --build "$T/app/build.json"
~~~

Expect two possible readers and one display. Two choices per reader and three display methods give **2 × 2 × 3 = 12** combinations. Inspect the original locations before running anything.

- `src/yajl_parser.c`, line 315 — Does changing the parser’s direct `strtod` call affect these inputs?
- `src/yajl_tree.c`, line 320 — Does this second reader need the same edit?
- `test/parsing/yajl_test.c`, line 88 — Which output method reproduces the transcript?

<details>
<summary>How would I describe another terminal application?</summary>

Use `$T/app/build.json` as a template beside your source directory. Declare the source inventory, ordered compiler arguments, link order and libraries. The build file supplies no repair locations. The [preparation code](guide/console/projects.py) and [case generator](guide/console/cases.py) show the exact schemas.

Use the `terminal6-v1` profile, with `argv` set to `[]` or `["-m"]`. Each valid row has a single-line `input`, an exact `stdout` fragment and an ordered `words` array. Encode each finite binary64 value as 16 lowercase hexadecimal digits. Put the final prompt or suffix in `tail`. Each negative entry supplies `input`, `stdout`, nonempty `stderr` and an integer `exit` from 0 to 125. Include both kinds of case. Prepare distinct selection and confirmation sets before choosing a solution.

This profile recognizes direct standard `strtod` calls and standalone literal `%f` or `%g` statements such as `printf("double: %g\n", value);` with a single `double`. Use the C locale, finite binary64, nearest-even rounding and masked traps. The caller must ignore the display call’s return value and floating-point flags. Dynamic formats, arbitrary command lines and programs requiring identical side effects across independent conversions need separate review. See the [terminal contract](guide/console/README.md) and [optional single-call API](guide/cformat/profiles/DECIMAL15.md).

</details>

### Select on 24 arrays

Activate your licensed QNX SDP 8 environment with `qcc`. You need `qemu-img`, `qemu-system-x86_64` and your authorized x86-64 QNX OS 8 raw disk. Check [guest compatibility](guide/calendar-lab.md#guest-compatibility) first. The runner expects `uname -srm` to print `QNX 8.0.0 x86pc` and the transfer partition to appear as `/dev/hd1t6`. Use a single agreed lock path for all runs sharing the guest. Keep the lock outside the project. Each guest uses a temporary disk overlay with networking disabled.

**Stop and inspect the sources, build and both case files.** Only use `--execute-reviewed` after review. Keep the same shell for the remaining steps.

~~~sh
read -r -p "QNX raw disk path: " DISK
read -r -p "Shared guest lock path: " LOCK
python3 -B -m portlab.console select --build "$T/app/build.json" \
  --data "$T/cases/select.json" --out "$T/search" --disk "$DISK" \
  --lock "$LOCK" --objective code --execute-reviewed
~~~

**Which result lets you continue?** An exit code of zero can mean `HOST_TEST`, `KEEP`, or `PROPOSED`. Only `PROPOSED` lets you continue to confirmation. For `KEEP`, retain the original. For `REVIEW`, stop and inspect the reported reason. [Check the selection statuses](guide/console/README.md#3-select-without-touching-the-source).

Read `$T/search/review.json` and compare the proposed diff with the original. Save the full 64-character `review` digest printed by **your selection** separately. In the recorded run the winner was `a9`. Adding `--host-only` to selection with a different output directory builds both targets and runs Linux only. Its `HOST_TEST` result cannot advance to confirmation.

### Confirm on 48 separate arrays

Enter the saved selection digest as `PIN`. The command verifies the selection and rejects reused input or overlapping binary64 words. This public seed reproduces a known fixture. For a new engineering decision, reserve new data before selection.

~~~sh
read -r -p "Selection review digest: " PIN
python3 -B -m portlab.console confirm --build "$T/app/build.json" \
  --selection "$T/search" --pin "$PIN" --data "$T/cases/confirm.json" \
  --out "$T/check" --disk "$DISK" --lock "$LOCK" --objective code --execute-reviewed
~~~

**Stop unless confirmation returns `ACCEPT`.** Keep both printed `review` digests outside the run directories. Match them to the files below before you verify the delivery.

- `PIN` — SHA-256 of `$T/search/review.json` from selection.
- `CONFIRM_PIN` — SHA-256 of `$T/check/review.json` from confirmation.

The `export` digest identifies the delivered tree. If a review digest differs, leave the original in place. Check that the files and saved digests came from the same run. Never replace a saved digest with the hash of a file that failed verification.

~~~sh
read -r -p "Confirmation review digest: " CONFIRM_PIN
python3 -B -m portlab.console verify-delivery --selection "$T/search" \
  --selection-pin "$PIN" --record "$T/check" --pin "$CONFIRM_PIN"
~~~

Expect `OFFLINE_RECHECK` with `delivery_intact: true` and `approval_issued: false`. This last command checks both decisions and the delivered source bytes without starting a guest.

### Inspect the result and roll back

If `a9` won, open `$T/check/a9.diff`. Compare the recorded finalists. Both `a5` and `a9` changed two calls and produced 55,712-byte files. The `code` objective favored `a9` because its allocated executable sections totaled 30,946 bytes versus 31,730 for `a5`. Measure execution time separately.

- `KEEP` — The original met the selection contract. Leave it in place.
- `REVIEW` — Read the reason. Check the input, reviewed hashes and unused destinations. Do not export.
- `PROPOSED` — Save the selection digest and use separate confirmation cases.
- `ACCEPT` — Keep `$T/check/delivery/source` with `$T/check/delivery/decision.json`.
- `OFFLINE_RECHECK` — Inspect integrity of an existing record. No new decision is issued.

For a separate rebuild, copy `$T/check/delivery/source` to an empty working directory. Inspect the compiler and link arrays under the winning key in `$T/check/builds.json`. Rebuild from the copy with the same toolchain and reviewed arguments in the recorded order. Run the newly built program on the confirmation cases and compare standard output, standard error, and exit status. A clean transcript alone cannot confirm the binary64 words.

For recovery, rebuild the untouched `$T/app/parser` using the `a0` recipe. No reverse patch to your working files is required. Keep the evidence and digests you need, then discard only temporary working copies you created. Choose a fresh output path for another run.

### Review the two calls

In the recorded YAJL result, compare these selected lines from the a9 patch with your own delivery. The [build record](replay/runs.json) gives the site order, choices and patch digest. See the [YAJL license](guide/console/YAJL-COPYING.txt).

~~~diff
- d = strtod((char *) buf, NULL);
+ d = pve_exact((char *) buf, NULL);
- printf("double: %g\n", doubleVal);
+ pve_line2("double: %g\n", doubleVal);
~~~

Why leave `src/yajl_tree.c` alone? Run `python3 -B replay/check.py --all` and compare `a9` with `a11`. Both pass all 48 confirmation arrays, so the extra reader edit in `a11` fixes no additional cases here. Extra edits need evidence of a benefit.

## 5. Follow a value into another process

Use the full current checkout and the Python setup from step 1. Skip this step if you only have the original YAJL ZIP. Which answer would you expect if a calculator displays 31427 and you ask whether its value is at least 31427?

~~~sh
python3 -B guide/threshold/check.py --row 1 --out threshold.html
~~~

Open the generated report. Compare the two words, then switch to Linux. Both systems made the same mistake. Changing only the display leaves the comparison unchanged. Expand **Compare the other approaches** to see why.

Now choose **Receiver set → QNX 8 → case 4**. Which process decided whether the value was at most 63220? The receiver got the bits, applied the limit itself and changed its answer from true to false. The original path got 14 of 96 boundary decisions wrong. The edited path got all 96 right.

If the file already exists, choose another output name. A source mismatch calls for a fresh, complete checkout of the same revision. Only the generated report needs to be discarded. [Inspect the reader and stage a separate trial](guide/threshold/README.md) to repeat the experiment with your own copy of TinyExpr.

## More labs

**Does a change in the last bit affect another process?** Use a checkout that contains [the archive exercise](guide/decision-path/README.md). Before opening the result, predict how a receiver would classify a supposedly unchanged snapshot if one of three readings differed by one binary64 step.

~~~sh
python3 -B guide/decision-path/check.py --row 0 --out receiver.html
~~~

Open the generated HTML file. Compare message 0 with 104 and 112. Why would a program that always answers MATCH fail? Check the three reference words and the saved snapshot before reading the explanation. The recorded QNX programs exchanged numeric words, so this exercise tests a different path from the printed YAJL output.

**Transfer the technique to a configuration file.** Reuse the review you generated for this checkout, or run `python3 -B workflow.py review --out first-review` with an unused directory name. The `approved` directory holds an earlier example. This review issues no new approval. Open `evidence.html` in the review directory, choose **TOML configuration**, select **tomlc17** and search for `384.941`. Compare the final hexadecimal digit, then clear the filter. Repeat for **tomlc99**. Each library was evaluated on a separate input set. Compare the original and adapted builds within the same experiment.

![QNX configurations with a stored value mismatch fell from 25 to zero for tomlc99 and 20 to zero for tomlc17. Each library had its own 69 configurations. For 384.941 the last hex digit changed from 4 to 3 in both libraries.](guide/config-replay.png)

- [JSON conversions](guide/json-lab.md) · See why a wider intermediate can still round twice. [Jansson document checks](guide/jansson/README.md) distinguish a wrong value from a rejected document.
- [Calendar](guide/calendar-lab.md) · See how a date can parse successfully and route a request to the wrong queue.
- [Paired readings](examples/telemetry/README.md) · Trace two conversions that preserve the same trend label while changing the stored values.
- [Archive checker](examples/archive/README.md) · Find the third conversion behind 20 false alarms that remain after two JSON readers are fixed.
- [Discovery](guide/discovery.md) · Explore measured subsets and a separate confirmation. The [mixed-document exercise](guide/mixed/README.md) checks Jansson successes and refusals together.
- [Shared sources](guide/linked-build.md) · Build two programs with Make or CMake and preserve the neighboring target.
- [Support matrix](guide/support.md) · Check which examples share inputs, where the limits lie and which tests apply to your project.

[Back to PVE](README.md) · [Source notices](THIRD_PARTY.md)
