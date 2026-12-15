# When a calculator prints 31427, is the value at least 31427?

Try this with **Python 3.11+** at the repository root. Use a full copy of this revision. On Windows, use `py -3` with a compatible interpreter. Pick unused report names.

~~~sh
python3 -B guide/threshold/check.py --row 1 --out threshold.html
python3 -B guide/threshold/check.py --set relay --row 4
~~~

Predict the result of `31426.999999999997 >= 31427` before looking at the bits. Open the file you generated in a browser with JavaScript enabled. The report starts at confirmation case 1. In that case, both builds print **31427**. The original calculator answers **true**. The edited program answers **false** because its stored value is one binary64 step below 31427.

The second command shows receiver case 4 in the terminal. Here the limit is **63220** and the QNX receiver’s reply changes from 1 to 0.

## Why the answer depends on the contract

Round **each literal once** to the nearest binary64 value, breaking ties to even, then compare. The independent check uses integer arithmetic and verifies the result against adjacent values using exact fractions. The display uses six significant digits here. Both nearest values and their immediate neighbors in this test set are close enough to an integer to print as that integer.

Try confirmation row 2. The decimal `31611.0000000000014` is above 31611, yet rounds to 31611. Comparing the binary64 value with `<= 31611` gives true. Exact decimal comparison gives false. A system requiring decimal arithmetic needs a different contract.

## What changed

The [upstream calculator](https://github.com/codeplea/tinyexpr/tree/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0) accumulates decimal digits itself. The earlier call search found a display call and no supported library reader. Neither display alternative corrected the comparisons.

[PVE's source inspection](../../portlab/span.py) now finds a local pointer that advances from a cursor and is written back just before a function returns its result. It checks declaration identities and source ranges. **This is a review hint.** Staging is limited to one pinned revision with one unambiguous site in `parse_number`. The generated edit passes the accepted character range to the existing [decimal helper](../../qualification/exact.h) before the cursor moves. The original parser still decides which characters to accept.

Of the candidates considered for selection, only the span edit passed all checks on both systems for the **36 boundary cases**. The original and both display alternatives each missed five decisions. A separately scripted manual patch matched the observed results of the span edit. It served as a control and was excluded from selection.

### Separate confirmation on 72 new boundary cases

| Approach | Wrong words | Wrong printed numbers | Wrong comparisons |
| --- | ---: | ---: | ---: |
| Original calculator | 31 | 0 | 16 |
| Earlier display alternative B | 31 | 0 | 16 |
| Earlier display alternative C | 31 | 0 | 16 |
| Scripted manual edit | 0 | 0 | 0 |
| Generated span edit | 0 | 0 | 0 |

Each column counts cases. The same counts occurred on Linux and QNX OS 8.0.0 in an x86-64 QEMU guest. The 16 errors were false positives. **A text comparison of the printed literals alone would miss every one.** Testing the actual comparison expressions catches them. Every phase also included eight simple controls and eight invalid inputs. All variants preserved those outcomes.

### What did the other process decide?

Select **Receiver set → QNX 8 → case 4**. The original word equals the limit, but the reference lies one step above it. Both programs display 63220. The receiver changes its answer to `<= 63220` from true to false. Try **Simple control** and **Invalid input**.

> **Invalid input · cases 104–111.** Both builds report a parse error. The [QNX receiver](relay.c#L83) replies `-1` without comparing a number. The sentence “The receiver compared the transmitted word with the limit” applies only to valid inputs.

The calculator evaluated each expression. A [separate caller](words.c) used the same library to write the literal's bits or error status to a file. A child read that file and sent the ID, status and word via `MsgSend`. The [QNX receiver](relay.c) used its own limit and operator to compare the word and reply. It never received the expected answer. Short, duplicate, out-of-order and invalid-state messages triggered errors. An empty receive timed out.

On **96 further boundary inputs**, the original receiver path gave eight false positives and six false negatives. The edited path gave neither. Linux reproduced the expression results. Only QNX ran this message exchange. These generated cases target rounding boundaries. They share a design across sets and cannot estimate field reliability.

## Inspect or rerun on Linux

Use x86-64 Linux, Python 3.11+, Clang 17 (`clang-17`), C headers and the C locale. Obtain your own copy of the [pinned revision](https://github.com/codeplea/tinyexpr/tree/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0). Set `SOURCE` to the absolute path of that checkout. The [bundled inspection example](../../qualification/upstream/tinyexpr/) lacks `repl.c`. Keep the original LF bytes of `tinyexpr.c`, `tinyexpr.h`, `repl.c` and `LICENSE`. Start in the PVE root.

~~~sh
T=$(mktemp -d)
python3 -B -m portlab.span inspect "$SOURCE/tinyexpr.c"
python3 -B -m portlab.span preview "$SOURCE"
~~~

Expect one site in `parse_number`. Inspect the diff and the input and output hashes. To try the edit, set `REVIEW` to the full `review` digest printed by the preview.

~~~sh
python3 -B -m portlab.span stage "$SOURCE" "$T/copy" --review "$REVIEW"
python3 -B guide/threshold/run.py "$SOURCE" "$T/linux" --review "$REVIEW"
~~~

The staged trial includes the original license, a marked source copy, the supporting header, PVE's license, a diff and a preview receipt. The experiment stages its own copy from the reviewed input. A changed file, stale digest or occupied destination stops the trial. Check the pinned revision and line endings, repeat the preview and use a new destination. Keep your original tree to undo the experiment. No code is installed.

### Add a QNX guest

Complete the [codelab setup](../../CODELAB_EN.md#4-run-on-qnx-8) with your licensed QNX SDP 8 environment, `qcc -Vgcc_ntox86_64`, QEMU and compatible read-only transfer drive. Set `DISK` to your raw image and `LOCK` to the lock file shared by all users of this guest. Review the runner before starting it.

~~~sh
python3 -B guide/threshold/run.py "$SOURCE" "$T/both" --review "$REVIEW" \
  --disk "$DISK" --lock "$LOCK" --execute-reviewed
~~~

Check `identity`, `builds.json`, the three result folders, `clean-builds.json` and `completed.json`. A missing completion record means the run is incomplete. The [offline record](record.json) binds the measured sources, inputs, observations and receiver decisions. Offline verification never approves a new run.

The selected QNX calculator grew from **28,016 to 32,328 bytes**. No speed or latency benefit is claimed. Scope is limited to the tested decimal literals, grammar and default rounding mode. Review flags, error handling, locale, exceptional values and other expressions separately.

**Beyond 800 digits.** [Try a separate long-literal experiment](long.md). The earlier edit falls back to the original parser when the digit buffer fills. That fallback can leave a wrong value even for a decimal equal to one.

[Return to the codelab](../../CODELAB_EN.md) · [Source notices](../../THIRD_PARTY.md)
