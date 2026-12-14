# The passing test that hid a wrong value

<a name="the-passing-test-that-hid-a-different-value"></a>

Take the second number in array 1. Both the original and selected programs print
`-263466`. Would an output test tell them apart?

From the repository root, run these commands with Python 3.11 or later. The
replay uses the standard library and recorded application measurements. It
needs no network, compiler or QNX guest. On Windows, use `python` if needed.

~~~sh
python3 -B replay/check.py --row 1 --text-only
python3 -B replay/check.py --row 1
~~~

Read the second input in each report. The `--text-only` option hides the binary64 representations from the report without disabling the underlying checks.

| QNX build | Text | Word passed to the display |
|---|---:|---|
| Original | -263466 | `c11014a9ffffffff` |
| Reader only | -263467 | `c11014aa00000000` |
| Display only | -263466 | `c11014a9ffffffff` |
| Both edits | -263466 | `c11014aa00000000` |
| Reference | -263466 | `c11014aa00000000` |

Changing the reader put the expected value into the display call. The printed result no longer matched the reference. The display edit restored the expected digits and preserved the corrected value.

<a name="how-often-would-the-text-test-miss-a-difference"></a>

## What would an output-only test miss?

~~~sh
python3 -B replay/check.py
~~~

This compares the **same 48 confirmation arrays** from the YAJL 2.1.0 diagnostic
CLI (`yajl_test -m`). Each array contains two numbers. A row earns a match in
a column only if **both** numbers meet that condition.

| QNX build | Both words | Both printed numbers | Both checks |
|---|---:|---:|---:|
| `a0` Original | 10 | 34 | 9 |
| `a1` Reader only | 48 | 28 | 28 |
| `a8` Display only | 10 | 40 | 10 |
| `a9` Both edits | 48 | 48 | 48 |

On the original QNX build, 34 arrays had the expected digits. Only 9 of those
also had the expected values. An output-only test would miss a value error in **25 of the 48 confirmation arrays**. The original and selected Linux builds each
passed both checks on all 48. These inputs deliberately exercise rounding
boundaries. The counts describe this batch and cannot estimate a field error rate.

Try three more observations.

~~~sh
python3 -B replay/check.py --row 3
python3 -B replay/check.py --row 11
python3 -B replay/check.py --negative 1
~~~

* Array 3, second number. The expected binary64 value is `480183.5`.
  At six significant digits the tie goes to the even number, `480184`.
  The original output was `480183`. The reader edit alone fixes this number.
* Array 11, second number. The original already passed the expected word,
  `4116b77a00000000`, but printed `372191` instead of `372190`.
* Malformed input `[20,}`. The diagnostic wrote a parse error to standard
  error and exited with status zero. The replay checks standard output,
  standard error and exit status on each of eight separate malformed inputs.

## Which changes mattered?

~~~sh
python3 -B replay/check.py --all
python3 -B replay/check.py --source
~~~

The first command displays all 12 combinations. The second additionally
compares 17 local source and license files with their recorded SHA-256 values
after normalizing CRLF to LF. Run that one from the full source checkout.

[Build records](runs.json) store three choices in this order.

| Site in the original YAJL 2.1.0 tree | Options | Selected |
|---|---|---|
| `src/yajl_parser.c` line 315 | Native or exact reader | Exact |
| `src/yajl_tree.c` line 320 | Native or exact reader | Native |
| `test/parsing/yajl_test.c` line 88 | Native, general or compact display | Compact |

The selected combination `a9` is `[1, 0, 2]`. Removing the first edit leaves
the display-only result (`a8`). Removing the display edit leaves the reader-only
result (`a1`). Changing the second reader as well (`a11`) adds no passing arrays.

The controller first requires all checks on both systems and enforces a QNX
executable size ceiling of 1.5 times the original. Among those candidates, the
`code` objective prefers fewer changed sites, then fewer bytes in allocated
executable sections, then smaller file size, then enumeration order.
`a5` and `a9` both use two edits and have equal file lengths of 55,712 bytes.
The measured sections total 31,730 and 30,946 bytes respectively. Execution time and memory use require separate measurements.

## What can be checked offline?

1. [Selection](select.json) contains 24 arrays. [Confirmation](confirm.json)
   contains 48 others with the same structure. The replay checks disjoint
   decimal tokens and binary64 words, then requires the same winner on each
   set. Each set of valid arrays ran in one batch per program.
2. [The verifier](check.py) parses each decimal token as a rational number.
   It scales to a binary64 significand and rounds ties to even using integer
   arithmetic. A separate decimal step rounds that exact binary value to six
   significant digits. This reference covers the finite normal magnitudes
   in these records. Linux is another measured system.
3. Each measurement row contains two printed strings followed by two word
   strings. The text came from an uninstrumented application. The words came
   from a **separate traced build**. Both runs had the same ordinary output
   and malformed responses. Identical samples share storage.
4. For each platform and combination, the replay reconstructs the complete
   application streams, including the array markers, final line, error messages
   and exit codes. It compares the hashes of all 96 streams with the recorded
   digests. A missing or changed evidence file stops the check.
5. The report compares the computed winner with the recorded decision and
   source tree digest. Its scope is consistency with this pinned snapshot.
   A matching digest confirms consistency with the record but cannot authenticate the measurement environment.
   Offline replay does not rebuild executables, inspect previously exported source trees, launch a QNX guest, or issue new approvals.

See the [hands-on codelab](../CODELAB_EN.md) for the wider workflow and
[the console guide](../guide/console/README.md) for a fresh target run.
The original programs ran on Linux and QNX OS 8.0.0 in an x86-64 QEMU guest.
YAJL source is supplied separately. See its [license notice](../guide/console/YAJL-COPYING.txt).

---

[PVE](../README.md) · [Compare the digits](../CODELAB_EN.md#1-compare-the-digits) · [Support matrix](../guide/support.md)
