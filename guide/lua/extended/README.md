# A plus sign exposed another lost unit

The [first fixed-output change](../fixed/README.md) covered plain `%f` and canonical precisions up to 18. A sign flag sent even a finite value back to the platform formatter. This follow-up changes only the validated decimal item in Lua 5.4.8's `str_format`. The generic double build retains its earlier [decimal input change](../decimal.md).

## Inspect the two signed examples

Run from the PVE root with Python 3.11+.

```sh
python3 -B guide/lua/extended/qualify.py --record guide/lua/extended/record
```

Look for `ACCEPT_RESTRICTED_LUA_DECIMAL_FORMATS`. Open lines 180 and 181 in the [QNX reference](record/qnx-fixed.txt) and the [QNX trial](record/qnx-extended.txt). These lines use `tonumber` on the original input strings. They show the row number, captured word, format, operand evaluations, byte count and output in brackets. The brackets are delimiters. Lua returns a string. Its byte count is measured with `#text`.

**Input `5e+22`**

Both builds stored `44a52d02c7e14af6`, exactly `49999999999999995805696`. Each `%+f` result was 31 bytes.

- Earlier output `+49999999999999995805695.000000`
- Extended output `+49999999999999995805696.000000`

**Input `9007199254740993.0`**

Both builds stored `4340000000000000`, exactly `9007199254740992`. Each `%+f` result was 24 bytes.

- Earlier output `+9007199254740991.999900`
- Extended output `+9007199254740992.000000`

The second input lies halfway between two representable values. Rounding ties to even selects the stored integer shown above. Correct output must describe that stored value. Checking output length alone missed both discrepancies.

## Which changes actually helped?

The [fixed plan](plan.json) assigns one separate binary64 word to each family and precision, with rotating flag and width patterns. Each of the five families spans 0 through 99 fractional or significant digits as specified by Lua. For `%g` and `%G` precision zero means one significant digit. The [generator](cases.py) deliberately samples extreme magnitudes and high precisions. These are stress results, with no claim about ordinary workload prevalence.

QNX results are shown as **reference → trial**. The Linux column applies to each build.

| Test | QNX | Linux |
| --- | ---: | ---: |
| `f` | 34/100 → 100/100 | 100/100 |
| `e` | 21/100 → 100/100 | 100/100 |
| `E` | 23/100 → 100/100 | 100/100 |
| `g` | 23/100 → 100/100 | 100/100 |
| `G` | 23/100 → 100/100 | 100/100 |
| **All five** | **124/500** → **500/500** | **500/500** |

The 500 rows are a subset of 662 finite decimal comparisons, including the two signed examples and 160 boundary rows. The earlier QNX build matched 266/662, the trial 662/662. The Linux reference matched 661/662 exact strings. Its row 666 returned `1.e+04` for `%#.4g`. The trial returned `1.000e+04`, retaining the zeros under the alternate-form flag. Both texts have the same numeric value. [Linux reference](record/linux-fixed.txt) · [Linux trial](record/linux-extended.txt).

**Try it.** In the second table of the QNX files, examine row 608. For `2.5` with `%+.0g`, the earlier result is `+3`. The trial prints `+2`. Why? After choosing one significant digit, the tie resolves to the even neighbor. At row 666 the rounded exponent crosses the presentation boundary. Choosing a style before rounding can select the wrong notation.

## Boundaries and controls

- The first 179 lines in each interpreter repeat [the earlier workload](../fixed/plan.json). All 39 decimal and five hexadecimal input words, six invalid inputs, eight historical outputs, 76 earlier independent fixed outputs, 12 boundary outputs and six invalid formats retain their expected behavior. Of 35 earlier native controls, 19 QNX texts changed to match the expanded decimal contract. The other 16 stayed unchanged. The earlier capture is preserved.
- The next 736 rows contain 521 distinct input words across all groups. They include the 662 finite decimal comparisons, 44 preserved hexadecimal outputs, 21 nonfinite controls and nine invalid specifications. Some boundary inputs repeat across different formats. Bare `%a` and `%A` allow equivalent normalized hexadecimal representations. Explicit hexadecimal precision is checked for unchanged native behavior only.
- The [helper](lua_decimal_format.h) accepts finite doubles with nearest rounding and a dot radix for `f e E g G`. Signed zero, `+`, space, alternate form, left alignment, zero filling, two-digit field widths and precisions are covered by the selected cases. The plan samples combinations and does not exhaust all permutations. The original Lua validation runs before this helper. Uppercase `%F` and dynamic stars are still invalid in Lua.
- The [patch](record/extended.patch) reads Lua's already evaluated number. It returns the byte count excluding the terminator, or a negative sentinel without writing when the helper declines. Lua's existing formatter handles those cases. The separate [C probe](guards.c) checks the three directed fallback modes, nearest rounding, a synthetic comma, capacity, errno, floating flags and evaluation counts. No installed comma locale is claimed.
- [QNX native C controls](record/qnx-guards.txt) and [Linux native C controls](record/linux-guards.txt) cover zero-size, exact-fit and truncated `snprintf` calls, dynamic `printf` arguments, uppercase `F` and native conversion metadata. The Lua patch makes no change to system libc. Native C output can still differ.

## Run your own guest

Use the [Linux prerequisites](../../../CODELAB_EN.md), Python 3.12+, the [pinned Lua 5.4.8 archive](../decimal-plan.json), Clang 17 and your licensed QNX SDP 8 setup. Set `ARCHIVE` and `DISK` to the local Lua archive and x86-64 QNX 8 raw disk. This exercise expects the same baseline compiler recipe and executable hashes as the earlier fixed exercise. A toolchain change requires a separate baseline.

```sh
OUT="$(mktemp -d)/lua-extended"
python3 -B guide/lua/extended/qualify.py --archive "$ARCHIVE" --disk "$DISK" --out "$OUT"
python3 -B guide/lua/extended/qualify.py --record "$OUT/record"
```

The runner builds both interpreters and a C control probe per system. The bundled capture used Linux and QNX OS 8.0.0 in x86-64 QEMU. Each receiver checks program and input digests. Replay validates the saved source change, build recipe, outputs and decision. Trust in a capture's origin requires an independent copy of the release digest or a measured run. For deployment review, compare the two C files and two headers in `approved/` with a separate Lua tree. Keep the original tree for rollback. Preserve the [Lua notice](../decimal-record/LUA-LICENSE) and [PVE license](../../../LICENSE).

[Per-row decision details](record/decision.json) · [Build hashes](record/build.json) · [Execution receipts](record/executions.json)

---

[PVE](../../../README.md) · [Codelab](../../../CODELAB_EN.md) · [Support matrix](../../../guide/support.md)
