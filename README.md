# PVE · Verify what a C program reads and prints on QNX 8

**A passing output test can hide a wrong value.** PVE uses Clang to find supported calls in C code, generates candidate patches and tests them on Linux and QNX 8.

For your own program, you supply build instructions, test inputs and expected results. In the YAJL lab, an independent calculation gives the expected values and printed digits. PVE selects a patch that passes both checks with the fewest changed calls. Once it passes confirmation on separate inputs, PVE exports a copy for review and leaves your original source tree intact.

[Try the codelab](CODELAB_EN.md) · [Watch the demo](https://www.youtube.com/watch?v=EgylMB4dI-E) · [Inspect your C file](CODELAB_EN.md#3-inspect-a-c-file) · [Run on QNX](guide/console/README.md) · [Limits](guide/support.md)

![YAJL on QNX. Of 48 arrays, 9 passed both checks, 25 printed correctly despite a value error and 14 failed the output check. With two calls changed, all 48 passed both checks.](guide/yajl-confirmation.png)

On QNX 8, the **YAJL 2.1.0** diagnostic printed both numbers correctly for 34 of 48 arrays. **In 25 of those 34, at least one underlying value was wrong.** With just the active reader and the display call changed, **48/48** arrays passed both checks, up from **9/48**.

[Inspect the record](replay/README.md) from [the measured source](https://github.com/Visuramin/pve-qnx/tree/8f4e1018b127e29c58a09f319801f3b46e1f6678). Later revisions update the guides and illustrations.

## Try the recorded case

From an extracted copy of this repository, use Python 3.11 or newer. On Windows use `python` or `py -3` in place of `python3`. No compiler, network connection or QNX license is needed for this step.

```sh
python3 -B replay/check.py --source
python3 -B replay/view.py --out walkthrough.html
```

1. Look for `Offline check passed  |  a9  |  No guest started`.
2. Open the generated HTML file in a browser with JavaScript enabled. Select **Original → array 1 → Second value → Show bits**.
3. Both rows show `-263466`. Compare the binary64 words, then switch to **Reader only** and **Both edits**. Which edit changes the value? Which one restores the digits?

**Another report.** If `walkthrough.html` already exists, use a new filename after `--out`, such as `walkthrough-2.html`.

**Terminal view.** Run `python3 -B replay/check.py --row 1`.

**If you see `Replay stopped`**, check the reported problem and rerun the first command from a clean copy of the same revision.

**Array 1 · Second value** — These numbers are one binary64 step apart. The test `value <= -263466.5` would yield **false** for the original QNX value and **true** for the reference. [Check that comparison yourself](CODELAB_EN.md#try-a-threshold).

~~~text
Source     Printed  Binary64 word
QNX        -263466  c11014a9ffffffff
Reference  -263466  c11014aa00000000
~~~

![Recorded report for array 1, second value. QNX and the reference show -263466 with different binary64 words. The original passes both checks on 9 of 48 arrays.](replay/array-one.png)

## Why two checks?

A display can round two neighboring doubles to the same text. Conversely, a program can receive the expected double and still print a different digit. An exact value check and a transcript check catch different failures.

For a real example we used the **YAJL 2.1.0 diagnostic CLI** (`yajl_test -m`), with two numbers per array. The table covers a separate confirmation batch on **QNX OS 8.0.0, x86-64 QEMU**. Each column counts arrays out of 48.

| Source variant | Both binary64 words match | Both printed numbers match | Both checks pass |
|---|---:|---:|---:|
| Original | 10 | 34 | 9 |
| Active reader only | 48 | 28 | 28 |
| Compact display only | 10 | 40 | 10 |
| **Active reader and compact display** | **48** | **48** | **48** |

On Linux, the original and patched builds matched the expected values and printed digits in all 48 arrays. For all eight malformed inputs, the patched program preserved the expected standard output, reported a parse error on standard error and exited with status zero.

These inputs stress rounding boundaries. They do not estimate the frequency of a problem in deployed software. [Inspect the confirmation data](replay/confirm.json) and [the decision and build sizes](replay/runs.json).

## From source to a reviewable change

1. **Locate.** Clang finds two possible readers and one display in the reviewed C11 project. Two choices per reader and three display choices give 12 combinations.
2. **Measure.** Run each variant on Linux and cross-compile with `qcc` for the QNX guest. Compare the ordinary output and a separate trace of the values with an independent arithmetic reference.
3. **Select.** Use 24 arrays, save the decision digest, then confirm on 48 separate arrays. The eight malformed inputs check error behavior separately.
4. **Review.** Inspect the change in the delivered source copy. The original project stays intact.

Four candidates passed. The two with the fewest edits, `a5` and `a9`, each changed two calls and left the second reader untouched.

<details>
<summary>Why did the patch need both edits?</summary>

Starting from `a9`, removing the reader edit caused **38 of 48** confirmation arrays to fail. Removing the display edit instead caused **20 of 48** to fail. The two groups share 19 arrays. You can [check both comparisons](CODELAB_EN.md#2-decide-which-edits-matter) against the recorded results.

</details>

- **File size.** Both QNX executables were 55,712 bytes, up **4,288 bytes** from the original 51,424.
- **Selection.** With `--objective code`, PVE chose `a9` because its executable sections occupied **784 fewer bytes** than those of `a5` (30,946 vs. 31,730).

These measurements describe size. Execution time requires a separate test.

**Live runs** require reviewed source and inputs, Linux, Clang 17, an authorized QNX SDP 8 with `qcc`, QEMU and a licensed x86-64 QNX OS 8 guest image. Bring the pinned upstream archive separately. Follow the [terminal lab](guide/console/README.md). The [controller](portlab/console.py) prepares variants. The [target runner](portlab/target.py) collects program results. The [offline checker](replay/check.py) reconstructs streams and recomputes the reference with independent arithmetic. A replay cannot approve a changed build.

## Explore other workflows

Two further examples show why the contract depends on the application.

- [Jansson 2.14](guide/jansson/README.md) · On QNX, the original CLI handled **24/44** valid documents correctly. The adapted CLI handled **44/44** and rejected all **8** negative controls.
- [Date parsing](guide/calendar-lab.md) exposed a weekday field that stayed at zero even after consuming the entire input. The selected changes reduced 11 differences in 40 cases to zero.

| Developer task | Where to start |
|---|---|
| Review your own supported C project | [Inspect a project and a proposed diff](guide/discovery.md) |
| Change one target while preserving its neighbor | [Controlled Make and CMake example](guide/linked-build.md) |
| Trace a false overflow in Jansson 2.14 | [Inspect document 2](guide/jansson/README.md#start-with-the-recorded-guest-output) · [Review the 44-document decision](jansson-record/decision.json) |
| Revisit cJSON, Parson, tomlc99, tomlc17, calendar and IPC records | Run `python3 -B workflow.py review --out first-review` with an unused directory name. Open `evidence.html` in that directory. |
| Understand a conversion's side effects | [Optional single-call receipt and limits](guide/cformat/profiles/DECIMAL15.md) |

Run the host test suite with `python3 -B -m unittest discover -s tests -v`. Some tests need Linux and a C toolchain. A host test pass alone does not qualify a target change.

## Where to stop

The terminal workflow handles direct `strtod` calls and a narrow class of standalone, literal, single-double `printf` calls using `%f` or `%g`. Use a dot radix, finite binary64 numbers, round-to-nearest with ties to even and code that does not depend on the output call's floating-point flags. Independent calls can disagree in flags and `errno`. Strict repeat equivalence remains unsupported. Only run source and recipes you have reviewed. The guest results do not establish timing guarantees or physical hardware performance.

## License and attribution

[MIT](LICENSE) for original PVE code. Retain the [third-party notices](THIRD_PARTY.md) and the applicable upstream licenses. QNX software, guest images and the YAJL archive are supplied separately. AI assisted implementation, testing and documentation. Numerical checks and candidate decisions use deterministic code.
