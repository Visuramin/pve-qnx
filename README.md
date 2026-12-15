# PVE · Verify numerical behavior in C on QNX 8

<a name="pve--verify-what-a-c-program-reads-and-prints-on-qnx-8"></a>

**A passing output test can hide a wrong value.** PVE helps you decide which C calls to change when porting a program from Linux to QNX 8. On the Linux host, PVE uses Clang to find supported conversion and formatting calls. It generates candidate patches and tests them on both systems.

In an x86-64 QEMU guest running QNX 8, the YAJL 2.1.0 diagnostic printed the expected digits for 34 of 48 arrays chosen to stress rounding boundaries. **In 25 of those 34, at least one wrong value reached the display call.** Changing two calls raised the number of arrays with correct values and text from **9 of 48 to 48 of 48**.

[Start offline](#quick-start-with-offline-verification) · [Codelab](CODELAB_EN.md) · [Demo](https://www.youtube.com/watch?v=M4wObQleLnM) · [Inspect a C file](CODELAB_EN.md#3-inspect-a-c-file) · [Run on QNX](CODELAB_EN.md#4-run-on-qnx-8) · [Evidence](#why-check-both-values-and-output) · [Scope](#scope-and-limitations)

<a name="try-the-recorded-case"></a>


## Quick start with offline verification

On GitHub, open the repository root at this revision and choose **Code → Download ZIP**. Extract it and open a terminal in the folder containing `workflow.py` and `replay/`.

Use **Python 3.11 or later**. On Windows, replace `python3` with `py -3` or `python` if it selects a compatible version. Offline replay requires no compiler, network access, or QNX license.

```sh
python3 -B replay/check.py --source
```

Look for `Offline check passed  |  a9  |  No guest started`. This verifies the recorded choice (`a9`). It cannot approve a new build.

![YAJL on QNX. Of 48 arrays, 9 passed both checks, 25 printed correctly despite a value error and 14 failed the output check. With two calls changed, all 48 passed both checks.](guide/yajl-confirmation.png)

### Inspect the first array

**Terminal** · Run `python3 -B replay/check.py --row 1` and compare **Input 2**.

**Browser** · Choose a new `.html` filename after `--out`.

```sh
python3 -B replay/view.py --out walkthrough.html
```

1. Open the generated HTML file in a browser with JavaScript enabled. Select **Original → array 1 → Second value → Show bits**.
2. The **QNX** and **Reference** rows both show `-263466`. Which hexadecimal digits differ in the two binary64 values?
3. Switch to **Reader only**, **Display only**, and **Both edits**. What changes each time? Which variant passes both checks?

**Find another case.** Select **Original** and choose **Next hidden mismatch**. The report jumps to the first wrong value in the next array whose printed digits match. With **Both edits**, the count falls to zero.

[Inspect the record](replay/README.md) · [Developer guide](#choose-your-next-step)

<details>
<summary>Check your answer for array 1</summary>

The reader edit restores the expected value but changes the printed result to `-263467`. The display edit alone leaves the value wrong. Of these four variants, only the combined edits pass both checks.

The two values are adjacent binary64 numbers. A caller testing `value <= -263466.5` would get **false** for the original QNX value and **true** for the reference. [Try this example](CODELAB_EN.md#try-a-threshold). The diagnostic itself used no such threshold.

~~~text
Source     Printed  Binary64 word
QNX        -263466  c11014a9ffffffff
Reference  -263466  c11014aa00000000
~~~

The screenshot shows the earlier viewer. The current report adds **Next hidden mismatch** and uses the same recorded values.

![Recorded report for array 1, second value. QNX and the reference show -263466 with different binary64 words. The original passes both checks on 9 of 48 arrays.](replay/array-one.png)

</details>

<details>
<summary>What if the replay stops?</summary>

Check `python3 --version` (`py -3 --version` on Windows) and look for `replay/confirm.json` in the current directory. If a digest differs, keep your edits and retry from a clean copy of the same revision. To keep an existing report, run `python3 -B replay/view.py --out walkthrough-2.html` with an unused filename.

</details>

<a name="why-two-checks"></a>

## Why check both values and output?

A reader can return a wrong value that still prints correctly. A display routine can print the wrong final digit even when the value is right.

The **YAJL 2.1.0** diagnostic (`yajl_test -m`) ran on **QNX OS 8.0.0 in an x86-64 QEMU guest**. Each column counts passing arrays out of 48. Both numbers in an array must match the reference for that check.

| QNX build | Values | Text | Both |
|---|---:|---:|---:|
| Original | 10 | 34 | 9 |
| Reader only | 48 | 28 | 28 |
| Display only | 10 | 40 | 10 |
| **Both edits** | **48** | **48** | **48** |

**Would you undo the reader edit?** It corrected the values in all 48 arrays, yet only 28 printed correctly, down from 34. Fixing the reader exposed a formatting error. With both edits, all 48 arrays passed both checks.

On Linux, both the original and patched builds passed both checks on all 48 arrays.

**Why check error messages?** For each of eight malformed inputs, the patched program preserved standard output, reported the expected parse error on standard error, and exited with status zero. An exit code check alone would miss the error.

These inputs deliberately stress rounding boundaries. The counts apply to this dataset and cannot predict error rates in deployed software. [Inspect the confirmation data](replay/confirm.json) and [the decision and build sizes](replay/runs.json).

### Why this matters for QNX

A C program can take a different branch after a port even when its logs look identical. PVE lets you review the [two calls that changed](CODELAB_EN.md#review-the-two-calls) and the evidence for each edit without rebuilding 12 variants by hand. The checkout includes the two edited lines and the [recorded patch digest](replay/runs.json). A [fresh run](CODELAB_EN.md#4-run-on-qnx-8) produces the full diff and the source tree you can rebuild. The [other experiments](#explore-other-workflows) trace differences into configuration values and decisions made by a receiving process.

## From source to a reviewable change

For your own program, supply build instructions, test inputs, and expected results. In the YAJL experiment, an independent calculation uses rational and decimal arithmetic to determine the expected binary64 values and printed digits.

1. **Analyze.** Clang locates two possible readers and one display call in the reviewed C11 project. Two options per reader and three display options yield 12 combinations.
2. **Measure.** PVE builds each variant for Linux and cross-compiles it with `qcc` for QNX. On each system it checks the printed digits and, in a separate build, the exact bits passed to the display.
3. **Select.** Candidates must pass both checks on 24 arrays and preserve eight expected error responses on both systems. The QNX executable can be at most 1.5 times the size of the original. PVE minimizes changed call sites first, then applies the [selected size objective](guide/console/README.md).
4. **Confirm and review.** Continue only from `PROPOSED`. Save the selection digest, then repeat the comparison on 48 separate arrays and eight new malformed inputs. Confirmation must select the same candidate and return `ACCEPT` before you use the exported copy. Your original tree stays intact. [Check the decision codes](guide/console/README.md#3-select-without-touching-the-source).

Before proposing a patch, PVE checks that the original passes on Linux and that its QNX results are complete. It removes each chosen edit in turn. Each removal must expose a failing row in a complete QNX run while the Linux comparison still passes.

Four candidates passed both checks on both datasets. The two with the fewest edits, `a5` and `a9`, changed only the active reader and the display. The selected patch uses the compact formatter.

<details>
<summary>Why did the patch need both edits?</summary>

Removing the reader edit from `a9` caused **38 of 48** confirmation arrays to fail. Removing the display edit instead caused **20** to fail. The two groups overlapped by 19 arrays, so **39 distinct arrays** failed at least one trial. [Check both comparisons](CODELAB_EN.md#2-decide-which-edits-matter).

</details>

- **File size.** The QNX executables for `a5` and `a9` were each 55,712 bytes, **4,288 bytes** larger than the 51,424-byte original.
- **Selection.** With `--objective code`, PVE chose `a9`. Its allocated executable sections totaled 30,946 bytes, **784 fewer bytes** than the 31,730 in `a5`.

Execution time requires a separate measurement.

## Choose your next step

| Goal | Start here |
|---|---|
| Preview your own C file | [Adapt the example](CODELAB_EN.md#inspect-your-own-reader) on Linux with Clang 17. For several translation units, [import a project](guide/import-project.md). |
| Measure a fresh build | [QNX setup and commands](CODELAB_EN.md#4-run-on-qnx-8) · [Terminal contract](guide/console/README.md). Bring the reviewed upstream archive, licensed QNX SDP 8 and your own x86-64 QEMU guest. |
| Trace a decision | [Controller](portlab/console.py) → [Target runner](portlab/target.py) → [Recorded results](replay/runs.json). [How the reference works](replay/README.md#what-can-be-checked-offline) · [Checker source](replay/check.py). |
| Check applicability | [Supported profiles and evidence](guide/support.md) · [Scope and limitations](#scope-and-limitations) |

The [measured YAJL revision](https://github.com/Visuramin/pve-qnx/tree/8f4e1018b127e29c58a09f319801f3b46e1f6678) pairs the original controller with its records. Its [ZIP](https://github.com/Visuramin/pve-qnx/archive/8f4e1018b127e29c58a09f319801f3b46e1f6678.zip) predates both receiver studies. Use the current checkout for the full [codelab](CODELAB_EN.md).

## Explore other workflows

### Recorded validation results

Each row counts either correct results or errors. The inputs and acceptance criteria vary by experiment.

| QNX experiment and measure | Original → adapted |
| --- | ---: |
| [YAJL](replay/README.md) · Arrays passing both checks | 9/48 → 48/48 |
| [Jansson 2.14](guide/jansson/README.md) · Valid documents processed correctly | 24/44 → 44/44 |
| [tomlc99](qualification-record/qnx-told.txt) · Configurations with a wrong value | 25/69 → [0/69](qualification-record/qnx-tnew.txt) |
| [tomlc17](qualification-record/qnx-mold.txt) · Configurations with a wrong value | 20/69 → [0/69](qualification-record/qnx-mnew.txt) |
| [Date parsing](guide/calendar-lab.md) · Cases with a mismatch | 11/40 → 0/40 |
| [Decimal formatting](guide/cformat/README.md) · Exact output matches | 228/600 → 600/600 |
| [Earlier QNX IPC study](guide/qnx-cost/README.md) · Incorrect receiver decisions with a known patch | 54/120 → 0/120 |
| [Archive](guide/decision-path/README.md) · False alarms on unchanged snapshots | 60/104 → 0/104 |
| [TinyExpr](guide/threshold/README.md) · Wrong comparisons on boundary cases | 16/72 → 0/72 |
| [TinyExpr receiver](guide/threshold/README.md#what-did-the-other-process-decide) · Wrong QNX decisions on separate cases | 14/96 → 0/96 |
| [TinyExpr long literals](guide/threshold/long.md) · Wrong comparisons with the earlier span edit and the optional replacement on two new sets | 12/24 → 0/24 and 8/16 → 0/16 |

The YAJL replay checks all 48 confirmation arrays. It covers only the YAJL experiment in this table. For decimal formatting and the earlier IPC study, the guides explain how to repeat the experiments. Their full raw runs are outside this repository.

**Can a value change a decision?** [Try TinyExpr offline](CODELAB_EN.md#5-follow-a-value-into-another-process). In all 72 boundary cases, the original calculator printed the expected digits. The reader edit corrected 16 comparisons on each system. In the separate [archive exercise](guide/decision-path/README.md), the receiver still flagged all eight deliberate changes after the patch eliminated the false alarms.

These x86-64 QEMU results apply to the recorded inputs. Do not pool the counts as independent observations or extrapolate them to other programs, field error rates, or physical hardware.

The adapted Jansson CLI also rejected all eight negative controls. [Inspect document 2](guide/jansson/README.md#start-with-the-recorded-guest-output) or [check the decision](jansson-record/decision.json). In the date experiment, a parser consumed the entire input yet left the weekday field at zero.

**Working with an existing project?** [Inspect a proposed diff](guide/discovery.md), [preserve a neighboring Make or CMake target](guide/linked-build.md) or [check a conversion’s side effects](guide/cformat/profiles/DECIMAL15.md).

**Browse earlier records.** To explore the earlier experiments, run `python3 -B workflow.py review --out first-review` with an unused directory name. Open `evidence.html` in that directory. The `approved` folder contains a previously recorded example. Replaying it does not approve a new build.

Run the host test suite with `python3 -B -m unittest discover -s tests -v`. Some tests require Linux and a C toolchain. Passing host tests alone does not establish correctness on the QNX target.

<a name="where-to-stop"></a>

## Scope and limitations

The terminal workflow supports direct calls to the standard `strtod` function and a narrow class of standalone `printf` statements. The format accepts an optional short literal prefix, one `%f` or `%g` conversion, and a trailing newline. The argument must be a single `double`.

Use finite binary64 values, the C locale with a decimal point, round-to-nearest with ties to even, and masked floating-point traps. The caller must ignore the formatting call’s return value and floating-point exception flags. Independent calls may differ in `errno` and exception flags. Review any code that requires identical side effects on repeated calls.

Run only source and recipes you have reviewed. Results obtained in QEMU do not establish execution-time guarantees or performance on physical hardware.

## License and attribution

[MIT](LICENSE) for original PVE code. Retain the [third-party notices](THIRD_PARTY.md) and the applicable upstream licenses. QNX software, guest images and the YAJL archive are supplied separately. AI tools assisted with implementation, testing, and documentation. Numerical verification and candidate selection use deterministic code.
