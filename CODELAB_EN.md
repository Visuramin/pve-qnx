# Can you trust a passing output test?

You are reviewing a change to a C program that prints JSON numbers. Its output matches the reference. Would you ship it?

You’ll learn to tell conversion errors from formatting errors, identify which calls need to change, and check a patch on inputs held back from selection.

Choose how far to go, or [explore other projects](#more-labs).

- **[Steps 1–2 · Replay](#1-compare-the-digits)** — Verify a recorded decision with a complete checkout and Python 3.11 or later. No SDK, extra packages, or network access required.
- **[Step 3 · Inspect](#3-inspect-a-c-file)** — Preview a C edit on x86-64 Linux with Bash, Clang 17, and C development headers. The preview does not run the application.
- **[Step 4 · Measure](#4-run-on-qnx-8)** — Add the reviewed YAJL archive, QEMU, and a licensed QNX environment to build and run on both systems.
- **[Step 5 · Trace a decision](#5-follow-a-value-into-another-process)** — Use Python to replay a recorded QNX receiver decision. You can skip steps 3 and 4 for this exercise.

**For all five steps**, open the repository root at this revision, choose **Code → Download ZIP** and extract the archive. This revision preserves the original YAJL measurements, adds stricter checks for incomplete traces and includes a [separate controller regression](replay/regression.json).

**Using the [original measured ZIP](https://github.com/Visuramin/pve-qnx/archive/8f4e1018b127e29c58a09f319801f3b46e1f6678.zip)?** Follow the guide bundled with that archive. It predates the `--for-profile` check in step 3 and the receiver exercise in step 5.

[Watch the YAJL walkthrough](https://www.youtube.com/watch?v=M4wObQleLnM&t=13s).

Open a terminal at the repository root, beside `workflow.py`. Run `python3 --version` (`py -3 --version` on Windows) and check for Python 3.11 or later. On Windows, replace `python3` with `py -3` throughout the offline exercises. The **YAJL 2.1.0 diagnostic program** (`yajl_test -m`) ran on the Linux host and in an x86-64 QEMU guest running QNX OS 8.0.0.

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

**Of these four builds, keep a9.** The reader edit alone (a1) exposes a formatting error. The display edit alone (a8) leaves the original value wrong. The two edits together fix both problems.

The two words represent adjacent binary64 values. At six significant digits, both can print as `-263466`. A single step can change several bits. In this pair, 34 bits differ.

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

Compare all 12 recorded combinations. The `--source` option checks 17 local source and license files against the [updated controller’s regression record](replay/regression.json). Six files differ from the [original YAJL experiment](replay/runs.json), but all 96 recorded stream digests match across the two runs.

~~~sh
python3 -B replay/check.py --all --source
~~~

Look for `Source files checked  |  17` and `Offline check passed  |  a9  |  No guest started`. Compare these four rows of the 12-row table for the same 48 confirmation arrays. For a check to pass, **both numbers** must match the reference. Compare the binary64 values first, then the printed text.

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

In array 3, return to **Input 2**. The original word is `411d4eddffffffff` and the expected word is `411d4ede00000000`, exactly `480183.5`. At six significant digits that tie rounds to the even integer `480184`. The reader edit alone changes the printed digits from `480183` to `480184`. The other arrays establish why the display edit also matters.

</details>

**Check error handling.** Predict the exit code for malformed input `[20,}`.

~~~sh
python3 -B replay/check.py --negative 1
~~~

The diagnostic writes a parse error to standard error and exits with **0**. Checking the exit code alone would miss the error. The replay checks both output streams and the exit code for eight variations of this malformed array. Each runs separately. The valid arrays run together in one process.

**Where does the reference come from?** The [offline checker](replay/check.py) uses rational arithmetic to reconstruct the nearest binary64 word, then decimal arithmetic to round the stored value for display. Linux is a second measured platform. The checker reconstructs and compares the digests of the recorded streams and verifies the decision. See the [record format and limits](replay/README.md), [selection](replay/select.json), [confirmation](replay/confirm.json) and [build records](replay/runs.json). Offline replay cannot issue a new approval.

**If replay stops**, run `python3 --version` and confirm that the current directory contains `replay/confirm.json`. For a source digest mismatch, retry from a fresh extraction of the same commit. Keep local edits separate. If only the HTML export fails because the file already exists, use `--out walkthrough-2.html` with a fresh name.

## 3. Inspect a C file

In a Linux Bash shell at the repository root, inspect [a meter that reads millimeters](examples/reading/reading.c). This example checks one line of text. You need Python 3.11+, Clang 17 and C development headers. Check that `clang-17 --version` succeeds. Look for version 17 in the first line. If the command fails, switch to a Linux environment with `clang-17` on your `PATH` or continue with [step 5](#5-follow-a-value-into-another-process). Under WSL, use a native Linux directory for working files. Keep the same shell open for all of step 3.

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

In a [separate recorded test of this reader](examples/reading/README.md), the original QNX build classified `384.941 mm` as `HIGH`. The adapted build returned `IN`, as required by the inclusive limit. Step 4 uses a different program. To continue offline, [follow a value into a second process](#5-follow-a-value-into-another-process).

### Inspect your own reader

Use a reviewed, standalone C11 file that reads one line from standard input. For multiple translation units, start with the [project importer](guide/import-project.md).

Before creating a single-file profile, run the read-only check below from the repository root. Substitute your own path.

~~~sh
python3 -B workflow.py inspect --for-profile --input examples/reading/reading.c
~~~

Look for `TRIAL` and exit code 0. A `REVIEW` decision returns 2. Check the filename, the selected declaration and any conditional definitions before proceeding. The check covers a direct reader in the reviewed host configuration. It cannot establish how an external library will bind on QNX.

1. In the [step 3 commands](#3-inspect-a-c-file), replace `examples/reading/reading.c` in **both** `init` and `verify` with your file path. Quote the path if the parent folder contains spaces. The filename itself must be a simple name such as `my_tank.c`. For `my tank.c`, use a separate copy named `my_tank.c` for both steps. Check any use of `__FILE__` before renaming a copy.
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

Use a native Linux working directory. The host exercises were checked with Ubuntu 24.04, Python 3.12.3, Clang 17.0.6 and C development headers. Use Python 3.11 or later. Supply your own [YAJL 2.1.0 tag tarball](https://codeload.github.com/lloyd/yajl/tar.gz/refs/tags/2.1.0) and retain the [ISC notice](guide/console/YAJL-COPYING.txt). The lab links the upstream diagnostic and library C files directly with C11, `-O2` and libm.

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

Use `terminal6-v1` with `argv` set to `[]` or `["-m"]`. Prepare separate selection and confirmation sets. Include both kinds of input in each set.

- **Valid batch.** Give each row a single-line `input`, its exact `stdout` fragment and one or more entries in `words`. List the finite binary64 values in display order, each as 16 lowercase hexadecimal digits. Put the final prompt or suffix in `tail`. The batch must exit with status zero. The ordinary build must leave `stderr` empty. Only `@pve6` records may appear there in the traced build.
- **Negative controls.** Run each input separately. Both builds must produce the specified `stdout`, nonempty `stderr` and integer `exit` status from 0 to 125. Choose inputs that fail before the first traced display call so a trace cannot alter the error response.

This profile recognizes direct standard `strtod` calls and standalone literal `%f` or `%g` statements such as `printf("double: %g\n", value);` with a single `double`. Use the C locale, finite binary64, nearest-even rounding and masked traps. The caller must ignore the display call’s return value and floating-point flags. Dynamic formats, arbitrary command lines and programs requiring identical side effects across independent conversions need separate review. See the [terminal contract](guide/console/README.md) and [optional single-call API](guide/cformat/profiles/DECIMAL15.md).

</details>

### Select on 24 arrays

Activate your licensed QNX SDP 8 environment. The build uses `qcc -Vgcc_ntox86_64`. You need `qemu-img`, `qemu-system-x86_64` and your authorized x86-64 QNX OS 8 raw disk. Use a local disk path without commas. Check [guest compatibility](guide/calendar-lab.md#guest-compatibility) first. The runner expects `uname -srm` to print `QNX 8.0.0 x86pc`. It mounts the transfer partition `/dev/hd1t6` read-only. Use a single agreed lock path for all runs sharing the guest. Choose a lock file in an existing directory outside the project. Each guest uses a temporary disk overlay with networking disabled.

**Stop and inspect the sources, build and both case files.** Only use `--execute-reviewed` after review. Keep the same shell for the remaining steps.

~~~sh
read -r -p "QNX raw disk path: " DISK
read -r -p "Shared guest lock path: " LOCK
python3 -B -m portlab.console select --build "$T/app/build.json" \
  --data "$T/cases/select.json" --out "$T/search" --disk "$DISK" \
  --lock "$LOCK" --objective code --execute-reviewed
~~~

**Which result lets you continue?** An exit code of zero can mean `HOST_TEST`, `KEEP`, or `PROPOSED`. Only `PROPOSED` lets you continue to confirmation. For `KEEP`, retain the original. For `REVIEW`, stop and inspect the reported reason. [Check the selection statuses](guide/console/README.md#3-select-without-touching-the-source).

Read `$T/search/review.json` and compare the proposed diff with the original. Save the full 64-character `review` digest printed by **your selection** separately. In the recorded run the winner was `a9`. Adding `--host-only` to selection with a different output directory builds both targets and runs Linux only. A `HOST_TEST` run saves Linux output without scoring it or writing `review.json`. Run a full selection before confirmation.

### Confirm on 48 separate arrays

Enter the saved selection digest as `PIN`. Confirmation checks the selection record, rejects reused inputs or overlapping binary64 words, and repeats the comparison. The same candidate must win again. This public seed reproduces a known fixture. For a new engineering decision, reserve new data before selection.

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

Expect `OFFLINE_RECHECK` with `"delivery_intact": true` and `"approval_issued": false`. This last command checks both decisions and the delivered source bytes without starting a guest.

### Inspect the result and roll back

If `a9` won, open `$T/check/a9.diff` to review the changes to the C files. Rebuild from a copy of `$T/check/delivery/source`, which also includes `exact.h`, `console6.h` and `PVE-LICENSE`.

Compare the recorded finalists. Both `a5` and `a9` changed two calls and produced 55,712-byte files. The `code` objective favored `a9` because its allocated executable sections totaled 30,946 bytes versus 31,730 for `a5`. Measure execution time separately.

- `KEEP` — The original met the selection contract. Leave it in place.
- `REVIEW` — Read the reason. Check the input, reviewed hashes and unused destinations. Do not export.
- `PROPOSED` — Save the selection digest and use separate confirmation cases.
- `ACCEPT` — Keep `$T/check/delivery/source` with `$T/check/delivery/decision.json`.
- `OFFLINE_RECHECK` — Inspect integrity of an existing record. No new decision is issued.

### Rebuild without changing the reviewed files

1. For each platform, start in a fresh copy of `$T/check/delivery/source`. Compiling creates object files and an `application` binary in the working directory.
2. In `$T/check/builds.json`, find the selected candidate, then `linux` or `qnx`. Review the commands before running them. With the recorded toolchain, run each `objects` entry’s `argv` in order, followed by `link`. Compare the SHA-256 of `application` with `binary` for that platform.
3. On the corresponding system, run the YAJL diagnostic with `-m`. Send the valid confirmation rows in one batch and run each malformed input separately. Compare both output streams and the exit status. A matching transcript alone cannot confirm the binary64 words.

To recover the original, repeat the build in a fresh copy of `$T/app/parser` using the `a0` entry. Keep your evidence and digests. Choose an unused output path for another run.

### Review the two calls

You can review these two calls from the recorded `a9` patch offline. If you ran the QNX exercise, compare them with your own delivery. The [build record](replay/runs.json) gives the site order, choices and patch digest. See the [YAJL license](guide/console/YAJL-COPYING.txt).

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

Open the generated file in a browser with JavaScript enabled. Under **Confirmation**, compare **Original** and **Span edit** for case 1. Both print `31427`. The edited value is one binary64 step below that limit, so `>= 31427` changes from true to false. Switch to **Linux** and check the same case. Expand **Compare the other approaches**. Why do the two display edits leave the comparison unchanged?

Choose **Receiver set → QNX 8 → case 4**. Who decided whether the value was at most 63220? The QNX receiver compared the transmitted word with its own limit. Its answer changed from true to false. On the 96 boundary cases in this separate set, the number of wrong receiver decisions fell from 14 to zero. Switching to Linux shows the calculator result only.

> **Invalid input (calculator cases 104–111).** The QNX receiver [replies `-1`](guide/threshold/README.md#what-did-the-other-process-decide) without comparing a number. The report’s sentence “The receiver compared the transmitted word with the limit” applies only to valid inputs.

If the file already exists, choose another name after `--out` and open the file you created. Without JavaScript, run `python3 -B guide/threshold/check.py --set relay --row 4`. For QNX, look for `1` in the original row and `0` in the edited row. If a source digest differs, keep your work and retry in a clean copy of the same revision. [Inspect the reader and stage a separate trial](guide/threshold/README.md) with your own copy of TinyExpr.

### Check your reasoning

Answer from your results before opening the notes.

1. How could two builds print the same digits and take different branches?
2. Why keep the reader edit when it makes the printed digits worse?
3. Which reader stayed unchanged, and why?
4. Does a successful replay qualify your new build?

<details>
<summary>Compare your answers with the evidence</summary>

1. [Array 1](#try-a-threshold) has adjacent values that give different answers to `value <= -263466.5`. That branch is an illustration. The TinyExpr receiver above made its own comparison on QNX.
2. On [array 1](#1-compare-the-digits), the reader restores the expected word and exposes the formatting error. Only the combined edits pass both checks among the four builds shown.
3. The reader in `src/yajl_tree.c` stayed native. [Compare a9 and a11](#review-the-two-calls). Editing it added no passing arrays.
4. Replay checks [saved measurements](replay/README.md#what-can-be-checked-offline). A new target claim needs a [new target run](#4-run-on-qnx-8).

</details>

## More labs
**Can a long decimal change a decision?** In the [long decimal exercise](guide/threshold/long.md), the seventh boundary input (zero-based index 6) rounds to 157 in binary64. Predict the result of `value <= 157`. Run `python3 -B guide/threshold/long_replay.py` for the two sets of totals. The optional replacement should report zero wrong comparisons in both sets. Inspect the individual record in the guide. What would a caller learn from the floating-point flags alone?


**Can a one-step difference trigger an alert in another process?** Use a checkout that contains [the archive exercise](guide/decision-path/README.md). Before opening the result, predict how a receiver would classify a supposedly unchanged snapshot if one of three readings differed by one binary64 step.

~~~sh
python3 -B guide/decision-path/check.py --row 0 --out receiver.html
~~~

Open the generated HTML file. Compare message 0 with 104 and 112. Why would a program that always answers MATCH fail? Check the three reference words and the saved snapshot before reading the explanation. In message 0, the reply changes from `CHANGED` to `MATCH`. Both builds report `CHANGED` for message 104 and `INVALID` for 112. The QNX receiver compared three words for each valid message. It skipped the comparison for invalid input.

**Two counts to distinguish.** The terminal’s `60 unchanged` counts replies that stayed the same across builds. The 104 unchanged snapshots are the inputs used to count false alarms. [See how the 120 replies break down](guide/decision-path/README.md#inspect-one-decision-offline).

**Transfer the technique to a configuration file.** Reuse the review you generated for this checkout, or run `python3 -B workflow.py review --out first-review` with an unused directory name. The `approved` directory holds an earlier example. This review issues no new approval. Open `evidence.html` in the review directory, choose **TOML configuration**, select **tomlc17** and search for `384.941`. Compare the final hexadecimal digit, then clear the filter. Repeat for **tomlc99**. The two sets share five fixed inputs, including `384.941`. The other 64 inputs in each set were generated separately. Compare the original and adapted builds within each library.

![QNX configurations with a stored value mismatch fell from 25 to zero for tomlc99 and 20 to zero for tomlc17. Each library ran 69 cases, five of them shared. For 384.941 the last hex digit changed from 4 to 3 in both libraries.](guide/config-replay.png)

- [JSON conversions](guide/json-lab.md) · See why a wider intermediate can still round twice. [Jansson document checks](guide/jansson/README.md) distinguish a wrong value from a rejected document.
- [Calendar](guide/calendar-lab.md) · See how a date can parse successfully and route a request to the wrong queue.
- [Paired readings](examples/telemetry/README.md) · Trace two conversions that preserve the same trend label while changing the stored values.
- [Archive checker](examples/archive/README.md) · Find the third conversion behind 20 false alarms that remain after two JSON readers are fixed.
- [Discovery](guide/discovery.md) · Explore measured subsets and a separate confirmation. The [mixed-document exercise](guide/mixed/README.md) checks Jansson successes and refusals together.
- [Shared sources](guide/linked-build.md) · Build two programs with Make or CMake and preserve the neighboring target.
- [Support matrix](guide/support.md) · Check which examples share inputs, where the limits lie and which tests apply to your project.

[Back to PVE](README.md) · [Source notices](THIRD_PARTY.md)
