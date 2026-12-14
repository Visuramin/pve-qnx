# PVE · Verify what a C program reads and prints on QNX 8

**A passing output test can hide a wrong value.** PVE uses Clang to find supported calls in C code, generates candidate patches and tests them on Linux and QNX 8.

In our YAJL 2.1.0 test, correct output hid wrong values in **25 arrays**. With two edits, **48/48** arrays passed both the value and output checks on QNX, up from **9/48**.

[Start offline](#try-the-recorded-case) · [Codelab](CODELAB_EN.md) · [Demo](https://www.youtube.com/watch?v=EgylMB4dI-E) · [Inspect a C file](CODELAB_EN.md#3-inspect-a-c-file) · [Run on QNX](CODELAB_EN.md#4-run-on-qnx-8) · [Evidence](#why-two-checks) · [Scope](guide/support.md)

## Try the recorded case

Extract the [measured source ZIP](https://github.com/Visuramin/pve-qnx/archive/8f4e1018b127e29c58a09f319801f3b46e1f6678.zip) or use a full checkout. Open a terminal beside `workflow.py`. Use **Python 3.11+**. On Windows, replace `python3` with `py -3` or `python`. Replay requires no compiler, network access or QNX license.

```sh
python3 -B replay/check.py --source
```

Look for `Offline check passed  |  a9  |  No guest started`.

![YAJL on QNX. Of 48 arrays, 9 passed both checks, 25 printed correctly despite a value error and 14 failed the output check. With two calls changed, all 48 passed both checks.](guide/yajl-confirmation.png)

### Inspect the first array

**Terminal** · Run `python3 -B replay/check.py --row 1` and compare **Input 2**.

**Browser** · Choose an unused HTML filename after `--out`.

```sh
python3 -B replay/view.py --out walkthrough.html
```

1. Open the generated HTML file in a browser with JavaScript enabled. Select **Original → array 1 → Second value → Show bits**.
2. Compare the two rows. Both print `-263466`. Which hexadecimal digits differ?
3. Switch to **Reader only**, **Display only** and **Both edits**. Which version gets the value and the printed digits right?

[Inspect the record](replay/README.md) · [Developer guide](#choose-your-next-step)

<details>
<summary>Check your answer for array 1</summary>

The reader edit corrects the value but changes the printed result to `-263467`. The display edit alone leaves the value wrong. Only the pair gets both right.

The two values below are one binary64 step apart. The test `value <= -263466.5` would yield **false** for the original QNX value and **true** for the reference. [Check that comparison yourself](CODELAB_EN.md#try-a-threshold).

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

## Why two checks?

Two adjacent doubles can print alike. A correct double can also print with a wrong final digit.

The **YAJL 2.1.0** diagnostic (`yajl_test -m`) read two numbers per array on **QNX OS 8.0.0 in x86-64 QEMU**. Of the 34 arrays whose digits matched, only nine also had both values right. Each column counts arrays out of 48 in the separate confirmation set.

| QNX build | Values match | Text matches | Both |
|---|---:|---:|---:|
| Original | 10 | 34 | 9 |
| Active reader only | 48 | 28 | 28 |
| Compact display only | 10 | 40 | 10 |
| **Both edits** | **48** | **48** | **48** |

On Linux, the original and patched builds matched the expected values and printed digits in all 48 arrays. For all eight malformed inputs, the patched program preserved the expected standard output, reported a parse error on standard error and exited with status zero.

These inputs stress rounding boundaries. They do not estimate the frequency of a problem in deployed software. [Inspect the confirmation data](replay/confirm.json) and [the decision and build sizes](replay/runs.json).

## From source to a reviewable change

For your own program, you supply build instructions, test inputs and expected results. In the YAJL lab, an independent calculation gives the expected values and printed digits. PVE selects a patch that passes both checks with the fewest changed calls.

1. **Locate.** Clang finds two possible readers and one display in the reviewed C11 project. Two choices per reader and three display choices give 12 combinations.
2. **Measure.** Run each variant on Linux and cross-compile with `qcc` for the QNX guest. Check ordinary output and a separate trace of the values against that reference.
3. **Select.** Use 24 arrays, save the decision digest, then confirm on 48 separate arrays. The eight malformed inputs check error behavior separately.
4. **Review.** After confirmation passes, PVE exports a separate copy. Your original source tree stays intact.

Four candidates passed. The two with the fewest edits, `a5` and `a9`, each changed two calls and left the second reader untouched.

<details>
<summary>Why did the patch need both edits?</summary>

Starting from `a9`, removing the reader edit caused **38 of 48** confirmation arrays to fail. Removing the display edit instead caused **20 of 48** to fail. The two groups share 19 arrays. You can [check both comparisons](CODELAB_EN.md#2-decide-which-edits-matter) against the recorded results.

</details>

- **File size.** Both QNX executables were 55,712 bytes, up **4,288 bytes** from the original 51,424.
- **Selection.** With `--objective code`, PVE chose `a9` because its executable sections occupied **784 fewer bytes** than those of `a5` (30,946 vs. 31,730).

These measurements describe size. Execution time requires a separate test.

## Choose your next step

| Goal | Start here |
|---|---|
| Preview your own C file | [Adapt the example](CODELAB_EN.md#inspect-your-own-reader) on Linux with Clang 17. For several translation units, [import a project](guide/import-project.md). |
| Measure a fresh build | [QNX setup and commands](CODELAB_EN.md#4-run-on-qnx-8) · [Terminal contract](guide/console/README.md). Bring the reviewed upstream archive, licensed QNX SDP 8 and your own x86-64 QEMU guest. |
| Trace a decision | [Controller](portlab/console.py) → [Target runner](portlab/target.py) → [Recorded results](replay/runs.json). The [offline checker](replay/check.py) recomputes the reference. A replay cannot approve a changed build. |
| Check applicability | [Supported profiles and evidence](guide/support.md) · [Where to stop](#where-to-stop) |

See the [measured revision](https://github.com/Visuramin/pve-qnx/tree/8f4e1018b127e29c58a09f319801f3b46e1f6678) for the exact code and records. Its ZIP includes earlier guides. Keep this page open for the current instructions.

## Explore other workflows

These earlier experiments have their own inputs and acceptance rules. Their results are separate from the YAJL counts above.

- [Jansson 2.14](guide/jansson/README.md) · On QNX, the original CLI handled **24/44** valid documents correctly. The adapted CLI handled **44/44** and rejected all **8** negative controls. [Inspect document 2](guide/jansson/README.md#start-with-the-recorded-guest-output) or [check the decision](jansson-record/decision.json).
- [Date parsing](guide/calendar-lab.md) exposed a weekday field that stayed at zero even after consuming the entire input. The selected changes reduced 11 differences in 40 cases to zero.

**Working with an existing project?** [Inspect a proposed diff](guide/discovery.md), [preserve a neighboring Make or CMake target](guide/linked-build.md) or [check a conversion’s side effects](guide/cformat/profiles/DECIMAL15.md).

**Browse earlier records.** For cJSON, Parson, tomlc99, tomlc17, calendar and IPC, run `python3 -B workflow.py review --out first-review` with an unused directory name. Open `evidence.html` in that directory.

Run the host test suite with `python3 -B -m unittest discover -s tests -v`. Some tests need Linux and a C toolchain. A host test pass alone does not qualify a target change.

## Where to stop

The terminal workflow handles direct `strtod` calls and a narrow class of standalone, literal, single-double `printf` calls using `%f` or `%g`. Use a dot radix, finite binary64 numbers, round-to-nearest with ties to even and code that does not depend on the output call's floating-point flags. Independent calls can disagree in flags and `errno`. Strict repeat equivalence remains unsupported. Only run source and recipes you have reviewed. The guest results do not establish timing guarantees or physical hardware performance.

## License and attribution

[MIT](LICENSE) for original PVE code. Retain the [third-party notices](THIRD_PARTY.md) and the applicable upstream licenses. QNX software, guest images and the YAJL archive are supplied separately. AI assisted implementation, testing and documentation. Numerical checks and candidate decisions use deterministic code.
