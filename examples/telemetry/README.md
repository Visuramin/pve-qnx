# Which of two decimal conversions should change?

A CSV reader stores two measurements and reports whether the second went up or down. Every trend label in this example agrees across Linux and QNX. Checking the stored numbers reveals errors in **53 of 116 original QNX output lines**.

In this lab you will locate the two calls, test a partial correction against a complete one, and decide when to keep the original program. Start with the recorded run. You can complete the first two steps offline with Python 3.11+ and a browser. Run all commands from the repository root. Use a new output directory each time.

## 1. Replay a real capture

```sh
demo=examples/telemetry
python3 -B workflow.py field --record "$demo/record" --out replay-pairs
```

Look for `OFFLINE_REPLAY_VERIFIED` and `ACCEPT`. Open `replay-pairs/evidence.html` locally. Replay checks the recorded source, edits, contract, build and execution receipts, and all four output streams. It recalculates the decision without starting a compiler, the C program or a guest.

In **Results**, select **QNX original differs**. Search for `8106275` and choose **Inspect +**. Row 13 reads `8106275.7326651,522749.3784573`. Each 16-digit hex word preserves the bits of one binary64 value.

Every build reports `DOWN` for row 13. Compare the words for each reading.

**Row 13 · Stored words**

**Expected and both Linux builds**

- Start `415eec48eee3fc29`
- Finish `411fe7f5838a4f7a`

**Original QNX**

- Start `415eec48eee3fc28`
- Finish `411fe7f5838a4f79`

**QNX with site 1 only**

- Start `415eec48eee3fc29`
- Finish `411fe7f5838a4f79`

**QNX with sites 1 and 2**

- Start `415eec48eee3fc29`
- Finish `411fe7f5838a4f7a`

[View row 13 in the recorded report](../../guide/paired-readings.png). Each original number is one representable step from its reference. Editing only the first call leaves the second error intact. The first-site-only result comes from the separate `partial` capture below.

<details>
<summary>Row 13 · Read the QNX words as text</summary>

The label stays the same. Compare the last digit in each pair of words.

**[Original](record/qnx_native.txt#L13) · DOWN**

1. `415eec48eee3fc28`
2. `411fe7f5838a4f79`

**[Both edits](record/qnx_trial.txt#L13) · DOWN**

1. `415eec48eee3fc29`
2. `411fe7f5838a4f7a`

</details>

Open **Source changes** to locate both replacements in [pairs.c](pairs.c). In **Receipt**, compare the source hash and selected IDs with [sites.json](record/sites.json). The report is self-contained. Store sensitive inputs, source and reports privately.

## 2. Make the tool say no

```sh
python3 -B workflow.py field --record "$demo/partial" --out replay-partial
```

Expect `REJECT`, exit status 2 and an evidence page. In a shell with `set -e`, run this command separately. **QNX trial differs** isolates the 22 remaining errors. A failed verification can also return 2, so check that the report exists and the JSON identifies a verified replay.

```sh
python3 -B workflow.py field --record "$demo/exact" --out replay-exact
python3 -B workflow.py field --record "$demo/offsets" --out replay-offsets
```

| Contract and sites | QNX matches, original → trial | Decision |
|---|---:|---|
| [Paired readings](record/decision.json), sites 1 and 2 | 63/116 → 116/116 | ACCEPT |
| [First column only](partial/decision.json), site 1 | 63/116 → 94/116 | REJECT |
| [Exact and invalid controls](exact/decision.json), sites 1 and 2 | 20/20 → 20/20 | KEEP |
| [Fresh inputs for the offset reader](offsets/decision.json), site 1 | 34/48 → 48/48 | ACCEPT |

Both Linux builds matched every row in these captures. Measurements used QNX OS 8.0.0 on an x86-64 QEMU guest. These are application output checks. They establish neither physical hardware behavior nor a speedup.

The paired workload has **8 exact controls, 96 generated pairs and 12 invalid inputs**. Among the 208 numeric words in the 104 valid pairs, 63 differed by one representable step on the original QNX build. Some rows contained two differences. The 53 affected rows all kept the same trend. Under **Expected INVALID**, inspect `1,2x` and `4,inf` to check trailing characters and nonfinite input. In the control group, inspect `-0.0,0.0` to see equal values with different sign bits.

**Decision rule.** Any mismatch in either Linux build or in the QNX trial triggers `REJECT`. When these three builds match every row, the original QNX output determines the decision. A mismatch there yields `ACCEPT`. An already matching original yields `KEEP`. Incomplete evidence stops verification.

## 3. Choose sites and inspect the diff

On Linux or WSL with Clang 17, inspect the C11 translation unit. This step runs the compiler only.

```sh
python3 -B workflow.py scan --input "$demo/pairs.c"
python3 -B workflow.py scan --input "$demo/pairs.c" --site 1 --site 2 --out pair-preview
cat pair-preview/source.patch
```

The first `strtod` sets `comma`. The second sets `end`. Check that the patch retains the arguments, delimiter checks, `errno` resets and output format. It should add the helper include and restore the original line mapping. A source preview remains `TRIAL` with target `UNMEASURED`. See the [site-selection guide](../../guide/multisite.md) for header, macro and configuration limits.

## 4. Freeze expectations before executing code

```sh
python3 -B "$demo/contracts.py" pair-plans
cmp pair-plans/pairs.json "$demo/record/contract.json"
```

The [generator](contracts.py) builds all four contracts from the source and deterministic inputs. It reads no application output. For each valid number it compares a decimal-to-rational conversion rounded to a Python float with [integer nearest-even rounding](../../qualification/cases.py). It preserves negative zero. The trend is computed from the decimal inputs. For your own near-equal pairs, decide whether the required comparison uses exact decimals or stored binary64 values before creating the contract.

Here is a two-row exercise using the supplied source hash. Both rows are controls. A run that matches them on every build should yield `KEEP`.

```json
{
  "title": "Signed zero and incomplete pairs",
  "source_sha256": "505187967b35932c02f09535d7ab652fa1eaf5f88e0c1faa7cbaaa47a3fc9a13",
  "selected": [1, 2],
  "defines": [],
  "rows": [
    {"group": "control", "input": "-0.0,0.0", "expected": "EVEN 8000000000000000 0000000000000000"},
    {"group": "invalid", "input": "1,", "expected": "INVALID"}
  ]
}
```

To use **your own program**, start from one reviewed, self-contained C11 file with a simple ASCII name other than `adapted.c`. The program must read newline-delimited input on standard input, print exactly one printable ASCII line per input in order, and exit successfully. Keep diagnostics off standard output. The fresh runner copies one file and uses system headers. For projects with local dependencies, first isolate the conversion in a small representative driver.

| Contract field | What to supply |
|---|---|
| `title` | A nonempty description of up to 100 characters. |
| `source_sha256` | The 64 lowercase hex digits returned by `scan` for the exact source bytes. |
| `selected` | Unique, increasing, positive IDs of eligible sites. Re-scan after changing code or flags. |
| `defines` | Up to 20 distinct simple macro names beginning with a letter, optionally followed by `=value`. Use letters, digits or underscores in values. Match the `-D` options used during scanning. |
| `rows` | 1–512 unique inputs. Each row has exactly `group`, `input` and `expected`. Each string has 1–240 printable ASCII characters. The runner adds line endings. |

Use a specification, exact calculation or independently reviewed fixtures for the expected lines. Include invalid inputs and already correct values. If the contract checks only the trend, it will miss the numeric differences demonstrated here.

## 5. Capture a fresh run on QNX

This optional step **executes your code** on Linux and inside a temporary guest. Review the source, patch, helper and contract first. Use a Linux or WSL environment with Clang 17, an activated licensed QNX SDP 8 environment, QEMU and a compatible local x86-64 raw QNX image. The [guest runner](../../portlab/target.py) expects a serial shell, the `Startup complete` marker, `QNX 8.0.0 x86pc` identity, a mountable second FAT disk, writable `/data`, OpenSSL and `base64`. The guest uses a disposable disk overlay with networking disabled.

```sh
python3 -B workflow.py doctor
disk=/path/to/your/qnx8-raw-image
python3 -B workflow.py field --input "$demo/pairs.c" \
  --contract pair-plans/pairs.json --disk "$disk" \
  --execute-reviewed --out fresh-pairs
```

The runner builds the original and trial separately with Clang on Linux and `qcc -Vgcc_ntox86_64` for QNX. It checks transferred programs and inputs, captures all four outputs and verifies the record before exposing the result. Look for `QNX_EXECUTED` and inspect `fresh-pairs/record/`. Save the reported `manifest_sha256` independently. Keep the matching engine version for replay.

**Second application challenge.** Review [reading.c](../reading/reading.c) and substitute `examples/reading/reading.c`, `pair-plans/offsets.json` and a new output directory. Its rows require a status, exact word, end position and error code. Explain why a status alone gives weaker evidence.

## 6. Export or roll back

An accepted fresh run creates `approved/`. Ordinary offline replay creates only the report. To export from replay, use an independently trusted manifest digest. The following value identifies the paired capture in this version. Verify the release you obtained before relying on it.

```sh
python3 -B workflow.py field --record "$demo/record" \
  --expect-sha256 985dafdb1ce49fa55808b44256e81863058804b125f0fe7c8b3c2360f7c9436f \
  --out verified-pairs
```

Check `exported` and inspect `approved/source.patch`. Keep `adapted.c` beside `exact.h` and retain `PVE-LICENSE` and the original notices. Build the adapted file in a separate checkout with the required math library. To roll back, point the build at the original source again. The workflow never replaces your input. `KEEP` and `REJECT` produce no approved overlay.

**Final check.** Change one digit of the pinned digest in the command and choose a new output path. Verification should stop before export. Then explain why a matching digest establishes consistency with the chosen record while the quality of its expected values still depends on the contract author.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Support matrix](../../guide/support.md)
