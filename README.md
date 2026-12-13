# PVE · Verify what a C program reads and prints on QNX 8

**Would you ship a port if the output test passed?** On QNX, the original YAJL diagnostic tool printed both expected numbers for **34 of 48** challenging JSON arrays. Only **9** of those arrays also had both expected values at the display call. Comparing output alone missed **25** arrays. After two call changes, **48 of 48** passed both checks.

PVE is a host tool for C developers. It finds supported calls in a reviewed build, tests alternative source edits on Linux and QNX, and shows which edits matter. Inspect the patch and the measurements before adopting a separate source copy.

[Start the codelab](CODELAB_EN.md) · [Inspect the records](replay/README.md) · [Run on QNX](guide/console/README.md) · [Scope](guide/support.md)

## Try the recorded case

From an extracted copy of this repository, use Python 3.11 or newer. On Windows use `python` or `py -3` in place of `python3`. No compiler, network connection or QNX license is needed for this step.

```sh
python3 -B replay/check.py --source
python3 -B replay/view.py --out walkthrough.html
```

A successful check ends with `Offline check passed  |  a9  |  No guest started`. Open the generated `walkthrough.html` in a browser with JavaScript enabled and click **Show bits**. For the second number in array 1, both rows say `-263466`. Compare the binary64 words. Switch to **Reader only**, then **Both edits**. To generate a second report, choose an unused filename such as `walkthrough-2.html`. If you see `Replay stopped`, restore a complete checkout of the same revision and rerun the first command. Without a browser, use `python3 -B replay/check.py --row 1`.

**Array 1 · Second value** — The two binary64 words differ by one step.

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

Linux stayed at 48/48. Eight malformed inputs retained their expected output, error stream and exit status. The inputs stress rounding boundaries. They do not estimate the frequency of a problem in deployed software. [Inspect the confirmation data](replay/confirm.json) and [the decision and build sizes](replay/runs.json).

## From source to a reviewable change

```text
Reviewed C11 recipe + expected behavior
             │
       Clang call sites ─── 2 × 2 reader choices, 3 display choices
             │
        12 candidates ──┬── Linux execution
                        └── qcc build → QNX 8 guest execution
             │
   Independent reference → normal output + traced values
             │
    Select on 24 arrays → lock the review → confirm on 48 new arrays
             │
      Inspect the diff and separate source copy
```

The selection uses a declared cost rule after correctness. The second reader stayed unchanged. Two correct two-edit candidates tied at 55,712 file bytes. With `--objective code` the compact one used 30,946 bytes of executable sections versus 31,730 for the general one. These counts measure space. They say nothing about speed. The original file was 51,424 bytes.

**Live runs** require reviewed source and inputs, Linux, Clang 17, an authorized QNX SDP 8 with `qcc`, QEMU and a licensed x86-64 QNX OS 8 guest image. Bring the pinned upstream archive separately. Follow the [terminal lab](guide/console/README.md). The [controller](portlab/console.py) prepares variants. The [target runner](portlab/target.py) collects program results. The [offline checker](replay/check.py) reconstructs streams and recomputes the reference with independent arithmetic. A replay cannot approve a changed build.

## Explore other workflows

| Developer task | Where to start |
|---|---|
| Review your own supported C project | [Inspect a project and a proposed diff](guide/discovery.md) |
| Change one target while preserving its neighbor | [Controlled Make and CMake example](guide/linked-build.md) |
| Trace a false overflow in Jansson 2.14 | [Recorded 44-document decision](jansson-record/decision.json) · [Mixed document lab](guide/mixed/README.md) |
| Revisit cJSON, Parson, tomlc99, tomlc17, calendar and IPC records | Run `python3 -B workflow.py review --out first-review`. Open `first-review/evidence.html`. |
| Understand a conversion's side effects | [Optional single-call receipt and limits](guide/cformat/profiles/DECIMAL15.md) |

Run the host test suite with `python3 -B -m unittest discover -s tests -v`. Some tests need Linux and a C toolchain. A host test pass alone does not qualify a target change.

## Where to stop

The terminal workflow handles direct `strtod` calls and a narrow class of standalone, literal, single-double `printf` calls using `%f` or `%g`. Use a dot radix, finite binary64 numbers, round-to-nearest with ties to even and code that does not depend on the output call's floating-point flags. Independent calls can disagree in flags and `errno`. Strict repeat equivalence remains unsupported. Only run source and recipes you have reviewed. The guest results do not establish timing guarantees or physical hardware performance.

## License and attribution

[MIT](LICENSE) for original PVE code. Retain the [third-party notices](THIRD_PARTY.md) and the applicable upstream licenses. QNX software, guest images and the YAJL archive are supplied separately. AI assisted implementation, testing and documentation. Numerical checks and candidate decisions use deterministic code.
