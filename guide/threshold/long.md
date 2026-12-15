# What happens at digit 801?

Start with `1.` and append 799 zeros. Then add one more zero. Should `==1` change?

With the earlier [span edit](README.md), the Linux calculator answered **true**, then **false**. Its integer helper counted every digit and stopped after 800. The fallback kept the original parser’s result. Accumulating the digits had already overflowed. Multiplication by an underflowed scale left a NaN.

The optional [longspan trial](../../portlab/longspan.py) uses the same reviewed cursor position. It keeps 800 significant digits and remembers whether any later digit is nonzero. That last detail matters when a discarded digit breaks an exact tie. [The integer routine](../cformat/profiles/directed.h) explains why the retained digits cover binary64 rounding boundaries.

## Inspect the recordings

From a full checkout, run Python 3.11 or later. On Windows use `py -3` with a compatible interpreter.

~~~sh
python3 -B guide/threshold/long_replay.py
~~~

The replay prints totals for two sets. The opening example with trailing zeros is a separate illustration. For a recorded case, open [the observations](long_results.json) and look at index 6 (the seventh row) in `boundary → qnx → span → observations`. Compare the same row under `longspan`.

The 801-digit input rounds to 157 in binary64. The earlier edit printed `-nan` and answered false for `value <= 157`. The optional edit printed `157` and answered true. Both rows still record the same floating-point flags.

The script checks the record and source digests, regenerates each input and computes a reference from exact fractions. Each literal has a separate comparison expression. The original REPL printed both lines. A [second client](long_words.c) captured their binary64 words, error numbers and floating-point flags.

| Set and build | Wrong values | Wrong printed literals | Wrong comparisons |
| --- | ---: | ---: | ---: |
| 24 boundary cases, original | 24 | 24 | 16 |
| 24 boundary cases, span | 18 | 18 | 12 |
| 24 boundary cases, longspan | 0 | 0 | 0 |
| 16 positive-exponent cases, original | 16 | 16 | 8 |
| 16 positive-exponent cases, span | 16 | 16 | 8 |
| 16 positive-exponent cases, longspan | 0 | 0 | 0 |

Linux and a QNX OS 8.0.0 x86-64 guest in QEMU gave the same counts. The first set uses 800, 801, 850 and 990 digits in the coefficient. The second uses leading fractional zeros, positive exponents and both signs. It was frozen separately and run after a clean rebuild. The inputs deliberately stress long literals. They do not estimate a field failure rate. The earlier 72-case study and 96 receiver decisions use different inputs.

**Try boundary case 7** (ID 6). Its value is `157 + 2^-46 − 10^-798`. Above 157 the spacing is `2^-45`. The exact decimal is greater than 157, yet just below the midpoint. It rounds to `4063a00000000000`, exactly 157. The earlier edit printed `-nan` and answered false to `<=157`. The new trial printed `157` and answered true. A comparison against the unrounded decimal would answer false.

## Build an isolated trial

Use x86-64 Linux, Python 3.11+, Clang 17, C11 headers and libm. Set `SOURCE` to your own checkout of [TinyExpr ba2e32bb](https://github.com/codeplea/tinyexpr/tree/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0) under its zlib license. Keep the original LF bytes of `repl.c`, `tinyexpr.c`, `tinyexpr.h` and `LICENSE`. The [four pinned hashes](../../portlab/span.py) are checked before staging. The trial includes both licenses and marks the altered source. The [inspection snapshot](../../qualification/upstream/tinyexpr/) omits `repl.c`, so use the full pinned checkout for this trial.

~~~sh
T=$(mktemp -d)
python3 -B -m portlab.longspan preview "$SOURCE"
~~~

Inspect the patch and file hashes. Set `REVIEW` to the full digest from this preview. A digest from the earlier span edit will fail. Use the same shell for the next commands.

~~~sh
set -eu
export LC_ALL=C
python3 -B -m portlab.longspan stage "$SOURCE" "$T/trial" --review "$REVIEW"
D="$T/trial"
W=guide/threshold/long_words.c
F="-std=c11 -O2 -D_XOPEN_SOURCE=700 -DTE_POW_FROM_RIGHT -Wall -Wextra"
clang-17 $F "$D/repl.c" "$D/tinyexpr.c" -lm -o "$T/repl"
clang-17 $F -I"$D" "$W" "$D/tinyexpr.c" -lm -o "$T/words"
for g in boundary power
do
  python3 -B guide/threshold/long_replay.py --group "$g" --inputs > "$T/$g"
  "$T/repl" < "$T/$g" > "$T/$g.txt" 2> "$T/$g.prompts"
  "$T/words" < "$T/$g" > "$T/$g.trace"
  python3 -B guide/threshold/long_replay.py --group "$g" --score "$T/$g" "$T/$g.txt" "$T/$g.trace"
done
~~~

Expect `Errors in value / text / decision 0 0 0` for each group. These counts exclude `errno` and floating-point flags. Check both separately in the trace. The unmodified REPL may warn about an unused `line` parameter. Its prompt stream contains one `> ` per line and one at EOF. Check build and process exit codes and keep the original input with both outputs. Scoring compares the supplied files and cannot authenticate a build or a guest. A mismatch returns 1. An invalid input file or incomplete trace returns 13. Restore a matched checkout, check the line endings and start again in an unused directory. Return to the unmodified source to undo the trial.

### Repeat on QNX

Use the [licensed QNX SDP 8 setup](../../CODELAB_EN.md#4-run-on-qnx-8) and an authorized, isolated QNX 8.0.0 x86-64 guest. Keep the variables and inputs from the Linux step.

~~~sh
qcc -Vgcc_ntox86_64 -D_QNX_SOURCE $F "$D/repl.c" "$D/tinyexpr.c" -lm -o "$T/qrepl"
qcc -Vgcc_ntox86_64 -D_QNX_SOURCE $F -I"$D" "$W" "$D/tinyexpr.c" -lm -o "$T/qwords"
sha256sum "$T/qrepl" "$T/qwords" "$T/boundary" "$T/power"
~~~

Reserve the shared guest lock and use a disposable disk overlay. Transfer those four files through your approved read-only media. In a new writable directory on the overlay, verify the copies with `openssl dgst -sha256` and make the programs executable. Run in that directory.

~~~sh
set -eu
export LC_ALL=C
uname -srm
for g in boundary power
do
  ./qrepl < "$g" > "$g.txt" 2> "$g.prompts"
  ./qwords < "$g" > "$g.trace"
done
~~~

Expect `QNX 8.0.0 x86pc`. Verify hashes when retrieving all output files. Score each text and trace pair on the host with the corresponding original input and `--group`. Keep Linux and guest files separate. Close only your own guest before releasing the lock.

## What the trial leaves unchanged

The parser still decides where a token ends. Use the C locale, nearest-even rounding, masked exceptions and ordinary floating-point semantics. The arithmetic helper accepts at most 4,096 bytes. The REPL’s smaller line buffer limits a complete expression to 1,022 bytes plus a newline. Unsupported spans keep the original value.

**The result can be finite while the floating-point flags still record an error.** On these long literals the separate client recorded flags 57 on both systems. Linux reported `errno` 34 and QNX reported 0. The edit preserves the parser’s intermediate effects. Applications that reject those flags or require traps need a separate policy. No performance or hardware claim follows from these runs.

[Return to the calculator study](README.md) · [Source notices](../../THIRD_PARTY.md)
