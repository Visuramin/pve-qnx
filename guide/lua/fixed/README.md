# When the number is right but the digits are wrong

On QNX 8 the [decimal-only Lua build](../decimal.md) stored the expected binary64 value for `5e+22`. Printing it with `string.format("%.6f", n)` lost one unit. This experiment keeps that parser and changes a single reviewed call inside Lua 5.4.8's `str_format`.

Both builds stored the same bits for each input. Compare the last digits of the QNX output.

**Input `5e+22` · Stored word `44a52d02c7e14af6`**

- Decimal-only build `49999999999999995805695.000000`
- Fixed-point build `49999999999999995805696.000000`

**Input `9007199254740993.0` · Stored word `4340000000000000`**

- Decimal-only build `9007199254740991.999900`
- Fixed-point build `9007199254740992.000000`

The second input is halfway between two representable numbers. Nearest-even rounding selects 9007199254740992. The output must describe that stored value.

## Check the claim offline

From the PVE root with Python 3.11 or newer, run

```sh
python3 -B guide/lua/fixed/qualify.py --record guide/lua/fixed/record
```

Expect `ACCEPT_LUA_RESTRICTED_FIXED`. Compare lines 2 and 7 in [the baseline](record/qnx-decimal.txt) and [the candidate](record/qnx-fixed.txt). The first 50 lines replay the earlier decimal workload. The next 129 lines restart numbering at 1. Each records a binary64 word read back from Lua, a format and a result enclosed in brackets, or an error.

QNX results are shown as **decimal only → fixed**. The Linux column applies to each build.

| Test | QNX | Linux |
| --- | ---: | ---: |
| Original eight outputs | 6/8 → 8/8 | 8/8 |
| Independent binary inputs, rows 1–76 | 24/76 → 76/76 | 76/76 |
| Boundary probes, rows 77–88 | 7/12 → 12/12 | 12/12 |

The [plan](plan.json) deliberately samples large magnitudes. These rates describe this workload. Two boundary probes reuse the historical words with bare `%f`. All four interpreters retained 39/39 decimal and 5/5 hexadecimal words and rejected all six malformed numeric strings. Each platform kept 35 native results byte-for-byte and rejected six invalid format specifications.

The independent series bypasses decimal parsing with `string.unpack`. The checker decodes each binary word as an integer ratio, scales by the selected power of ten, rounds once with ties to even and cross-checks Python's fixed-point output. [Decisions and differing row numbers](record/decision.json) · [Compiler recipes and source hashes](record/build.json) · [Execution receipts](record/executions.json)

## Understand the boundary

The [source patch](record/fixed.patch) runs after Lua validates the format and obtains the argument. It uses that local value once. The [adapter](lua_fixed.h) handles finite binary64 values at round-to-nearest with a period radix and only plain `%f` or canonical precisions from `%.0f` through `%.18f`. Lua still manages its own buffer. The adapter checks room for the terminator before copying and returns the byte count without that terminator. A negative result leaves the buffer untouched so the original Lua call supplies its own count.

Widths, signs, padding, noncanonical precisions, extended precisions, nonfinite values and other format families retain native behavior. **Native results may still be inaccurate.** For example, row 95 shows `%+f` still losing one unit on this QNX build. Rows 89–94 cover `e E g G a A`. Uppercase `%F` remains a Lua error.

The [C guard probe](guards.c) separately exercises three directed rounding modes, a synthetic comma radix, exact-fit and short buffers, and preservation of `errno`. The CLI captures use the C locale and default rounding. The comma test supplies the radix directly. No installed non-C locale is claimed.

## Rebuild on an isolated guest

Use the [Linux prerequisites](../../../CODELAB_EN.md), Python 3.12+, Clang 17, QEMU and your licensed QNX SDP 8 environment. Set `ARCHIVE` to a local copy of the original Lua 5.4.8 tarball and `DISK` to a raw QNX 8 x86-64 image. The tool checks the [archive digest](../decimal-plan.json) before extraction.

```sh
OUT="$(mktemp -d)/lua-fixed"
python3 -B guide/lua/fixed/qualify.py --archive "$ARCHIVE" --disk "$DISK" --out "$OUT"
python3 -B guide/lua/fixed/qualify.py --record "$OUT/record"
```

The runner builds two interpreters and a guard probe for each platform. It checks transferred files, captures the QNX guest identity and verifies program and output digests. The bundled run used QNX OS 8.0.0 x86-64 in QEMU. Offline replay checks record consistency. It depends on the integrity of the source and receipts you received.

After acceptance, inspect `approved/` and its license notices. To use the result, copy its two C units and three headers into `src/` in a **separate** Lua 5.4.8 tree with the same default double configuration. Retain the untouched tree for rollback. A failed trial cannot publish an approved overlay. The Lua archive, SDK, disk image and programs stay outside the package.

[Lua license for both patches](../decimal-record/LUA-LICENSE) · [PVE license](../../../LICENSE)

---

[PVE](../../../README.md) · [Codelab](../../../CODELAB_EN.md) · [Support matrix](../../../guide/support.md)
