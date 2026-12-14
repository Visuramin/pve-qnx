# PVE · Verify numerical behavior in C on QNX 8

<a name="pve--verify-what-a-c-program-reads-and-prints-on-qnx-8"></a>

**A passing output test can hide a wrong value.** PVE uses Clang to locate supported conversion and formatting calls in C code. It generates candidate patches and tests both values and printed output on Linux and QNX 8.

In the YAJL 2.1.0 experiment on QNX 8, **25 of 48** confirmation arrays printed correctly despite at least one wrong value. Changing just two calls raised the number of arrays passing both checks from **9/48 to 48/48**.

[Start offline](#quick-start-with-offline-verification) · [Codelab](CODELAB_EN.md) · [Demo](https://www.youtube.com/watch?v=EgylMB4dI-E) · [Inspect a C file](CODELAB_EN.md#3-inspect-a-c-file) · [Run on QNX](CODELAB_EN.md#4-run-on-qnx-8) · [Evidence](#why-check-both-values-and-output) · [Scope](guide/support.md)

<a name="try-the-recorded-case"></a>

## Quick start with offline verification

Extract the [measured source ZIP](https://github.com/Visuramin/pve-qnx/archive/8f4e1018b127e29c58a09f319801f3b46e1f6678.zip) or use a full checkout. Open a terminal at the repository root, beside `workflow.py`. Use **Python 3.11 or later**. On Windows, replace `python3` with `py -3` or `python` if it selects a compatible version. Offline replay requires no compiler, network access, or QNX license.

```sh
python3 -B replay/check.py --source
```

Look for `Offline check passed  |  a9  |  No guest started`.

![YAJL on QNX. Of 48 arrays, 9 passed both checks, 25 printed correctly despite a value error and 14 failed the output check. With two calls changed, all 48 passed both checks.](guide/yajl-confirmation.png)

### Inspect the first array

**Terminal** · Run `python3 -B replay/check.py --row 1` and compare **Input 2**.

**Browser** · Specify an unused HTML filename with `--out`.

```sh
python3 -B replay/view.py --out walkthrough.html
```

1. Open the generated HTML file in a browser with JavaScript enabled. Select **Original → array 1 → Second value → Show bits**.
2. Both rows show `-263466`. Which hexadecimal digits differ in the two binary64 values?
3. Switch to **Reader only**, **Display only**, and **Both edits**. What changes each time? Which variant passes both checks?

[Inspect the record](replay/README.md) · [Developer guide](#choose-your-next-step)

<details>
<summary>Check your answer for array 1</summary>

The reader edit restores the expected value but changes the printed result to `-263467`. The display edit alone leaves the value wrong. Of these four variants, only the combined edits pass both checks.

The two values below are adjacent binary64 numbers. The comparison `value <= -263466.5` would be **false** for the original QNX value and **true** for the reference. This illustrates a decision a caller could make. The YAJL diagnostic itself did not test this threshold. [Check that comparison yourself](CODELAB_EN.md#try-a-threshold).

~~~text
Source     Printed  Binary64 word
QNX        -263466  c11014a9ffffffff
Reference  -263466  c11014aa00000000
~~~

![Recorded report for array 1, second value. QNX and the reference show -263466 with different binary64 words. The original passes both checks on 9 of 48 arrays.](replay/array-one.png)

</details>

<details>
<summary>What if the replay stops?</summary>

Check `python3 --version` (`py -3 --version` on Windows) and look for `replay/confirm.json` in the current directory. If a digest differs, keep your edits and retry from a clean copy of the same revision. To keep an existing report, run `python3 -B replay/view.py --out walkthrough-2.html` with an unused filename.

</details>

<a name="why-two-checks"></a>

## Why check both values and output?

Two distinct binary64 values can print identically. A correctly parsed value can also print with the wrong final digit. Either check alone can miss a failure.

The **YAJL 2.1.0** diagnostic (`yajl_test -m`) processed two numbers per array on **QNX OS 8.0.0 in an x86-64 QEMU guest**. Of the 34 arrays that printed correctly, only nine also had both values right. Each column counts how many of the 48 confirmation arrays passed its check for **both numbers**.

| QNX build | Both binary64 values match | Both printed numbers match | Both checks pass |
|---|---:|---:|---:|
| Original | 10 | 34 | 9 |
| Active reader only | 48 | 28 | 28 |
| Compact display only | 10 | 40 | 10 |
| **Both edits** | **48** | **48** | **48** |

On Linux, the original and patched builds matched the expected values and printed digits in all 48 arrays. For all eight malformed inputs, the patched program preserved the expected standard output, reported a parse error on standard error, and exited with status zero as expected. Checking the exit status alone would miss those errors.

These inputs deliberately stress rounding boundaries. The counts apply to this dataset and cannot predict error rates in deployed software. [Inspect the confirmation data](replay/confirm.json) and [the decision and build sizes](replay/runs.json).

### Why this matters for QNX

A port can compile and pass output tests while a different value changes a threshold decision. PVE helps you trace a discrepancy to specific calls and compare fixes before adopting one. The [configuration and messaging experiments](#explore-other-workflows) show how to check stored values and decisions in receiving processes.

## From source to a reviewable change

For your own program, supply build instructions, test inputs, and expected results. In the YAJL experiment, an independent calculation uses rational and decimal arithmetic to determine the expected binary64 values and printed digits.

1. **Analyze.** Clang locates two possible readers and one display call in the reviewed C11 project. Two options per reader and three display options yield 12 combinations.
2. **Measure.** PVE builds each variant for Linux and cross-compiles it with `qcc` for QNX. On each system, it checks ordinary output and separately traced values against the same reference.
3. **Select.** Candidates must pass both checks on 24 arrays and preserve the expected responses to eight malformed inputs on both systems. The QNX executable can be at most 1.5 times the size of the original. PVE minimizes changed call sites first, then applies the [selected size objective](guide/console/README.md).
4. **Confirm and review.** Save the selection digest and confirm the choice on 48 separate arrays and the error cases. Only after confirmation passes does PVE export a separate source copy. Your original tree stays intact.

Four candidates passed both checks on both datasets. The two with the fewest edits, `a5` and `a9`, each changed two calls and left the second reader untouched.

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
| Trace a decision | [Controller](portlab/console.py) → [Target runner](portlab/target.py) → [Recorded results](replay/runs.json). The [offline checker](replay/check.py) recomputes the reference. Replay verifies the records without validating or approving a new build. |
| Check applicability | [Supported profiles and evidence](guide/support.md) · [Scope and limitations](#scope-and-limitations) |

The [measured revision](https://github.com/Visuramin/pve-qnx/tree/8f4e1018b127e29c58a09f319801f3b46e1f6678) contains the exact code and measurement records. Its ZIP includes earlier guides. Follow this page for current instructions.

## Explore other workflows

### Recorded validation results

Each row compares the original and adapted builds in one QNX experiment. The first row summarizes the YAJL confirmation set above. Each experiment has its own acceptance criteria.

| Experiment | What the count measures | Original | Adapted |
|---|---|---:|---:|
| [YAJL 2.1.0](replay/README.md) | Arrays passing both checks | 9/48 | 48/48 |
| [Jansson 2.14](guide/jansson/README.md) | Valid documents processed correctly | 24/44 | 44/44 |
| [tomlc99](qualification-record/qnx-told.txt) | Configurations with a stored value mismatch | 25/69 | [0/69](qualification-record/qnx-tnew.txt) |
| [tomlc17](qualification-record/qnx-mold.txt) | Configurations with a stored value mismatch | 20/69 | [0/69](qualification-record/qnx-mnew.txt) |
| [Date parsing](guide/calendar-lab.md) | Cases with a parsing discrepancy | 11/40 | 0/40 |
| [Decimal formatting](guide/cformat/README.md) | Exact output matches | 228/600 | 600/600 |
| [QNX IPC](guide/qnx-cost/README.md) | Incorrect receiver decisions | 54/120 | 0/120 |

These x86-64 QEMU results apply to the recorded inputs. Do not pool the counts as independent observations or extrapolate them to other programs, field error rates, or physical hardware.

The adapted Jansson CLI also rejected all eight negative controls. [Inspect document 2](guide/jansson/README.md#start-with-the-recorded-guest-output) or [check the decision](jansson-record/decision.json). In the date experiment, a parser consumed the entire input yet left the weekday field at zero.

**Working with an existing project?** [Inspect a proposed diff](guide/discovery.md), [preserve a neighboring Make or CMake target](guide/linked-build.md) or [check a conversion’s side effects](guide/cformat/profiles/DECIMAL15.md).

**Browse earlier records.** For cJSON, Parson, tomlc99, tomlc17, calendar and IPC, run `python3 -B workflow.py review --out first-review` with an unused directory name. Open `evidence.html` in that directory.

Run the host test suite with `python3 -B -m unittest discover -s tests -v`. Some tests require Linux and a C toolchain. Passing host tests alone does not establish correctness on the QNX target.

<a name="where-to-stop"></a>

## Scope and limitations

The terminal workflow supports direct calls to the standard `strtod` function and a narrow class of standalone `printf` statements. The format must contain a short literal prefix, one `%f` or `%g` conversion, and a trailing newline. The argument must be a single `double`.

Use finite binary64 values, the C locale with a decimal point, round-to-nearest with ties to even, and masked floating-point traps. The caller must ignore the formatting call’s return value and floating-point exception flags. Independent calls may differ in `errno` and exception flags. Strict repeat equivalence remains unsupported.

Run only source and recipes you have reviewed. Results obtained in QEMU do not establish execution-time guarantees or performance on physical hardware.

## License and attribution

[MIT](LICENSE) for original PVE code. Retain the [third-party notices](THIRD_PARTY.md) and the applicable upstream licenses. QNX software, guest images and the YAJL archive are supplied separately. AI tools assisted with implementation, testing, and documentation. Numerical verification and candidate selection use deterministic code.
