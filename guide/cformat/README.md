# Does the output describe the stored number?

Run the focused checks from the source root with Python 3.11 or newer.

```sh
python3 -B -m unittest discover -s tests -p test_cformat12.py -v
```

The tests compare an integer-ratio oracle with Python formatting on 804 decimal requests. A Linux test needs Clang 17 and reports a skip elsewhere. This step does not execute code on the QNX target.

## Follow one number

On QNX 8.0.0 x86pc, the original tomlc99 `toml_cat` printed `-10842395068603391.999900` for the input `-10842395068603392.0`. The stored binary64 word `c343428ce94a0e00` represents that integer exactly. Changing the table formatting call corrected this line but left eight array fields wrong.

The selection check covered 20 fields in one document and verified all surrounding text. The table counts fields with the expected output.

| Formatting calls changed | QNX | Linux |
|---|---:|---:|
| None | 4/20 | 20/20 |
| Table only | 12/20 | 20/20 |
| Array only | 12/20 | 20/20 |
| Both | 20/20 | 20/20 |

A separate driver calls Jansson 2.14's `jsonp_dtostr` function. Its `snprintf(buffer, size, "%.*g", precision, value)` uses dynamic precision. The exercise verifies the returned byte count and text after Jansson's exponent cleanup. This is a library test with exact bit inputs. The application's own entry point is exercised separately by the [Jansson tutorial](../jansson/README.md).

## Reproduce locally

Review the [pinned sources and licenses](../../THIRD_PARTY.md) and this directory before granting execution. A fresh run requires Linux x86-64, Python 3.12+, Clang 17, a licensed and initialized QNX SDP 8 with qcc, QEMU, and the local raw QNX 8.0.0 x86pc disk expected by [the guest runner](../../portlab/target.py). Also supply the external Jansson 2.14 archive matching [the pinned digest](../jansson/qualification.json). Set `PVE_JANSSON` and `PVE_DISK` to their paths. Reserve the local guest for this run. Each invocation needs a new output path outside the source tree. Run from the PVE source root.

```sh
run=$(mktemp -d)
python3 -B guide/cformat/trial.py --allow-run --archive "$PVE_JANSSON" --disk "$PVE_DISK" --out "$run/selection"
python3 -B guide/cformat/trial.py --allow-run --archive "$PVE_JANSSON" --disk "$PVE_DISK" --out "$run/validation" --validation-of "$run/selection"
python3 -B guide/cformat/trial.py --record "$run/validation"
```

For another clean build with the same validation seed, keep the original paths and use a fresh copy of the same source revision.

```sh
python3 -B guide/cformat/trial.py --allow-run --archive "$PVE_JANSSON" --disk "$PVE_DISK" --out "$run/repeat" --validation-of "$run/selection" --repeat "$run/validation"
```

The first run measures all subsets of the discovered formatting calls in the two reviewed programs. Validation locks that search and the engine before a separate Python process generates a new random seed. The same generator and contracts apply. Check the actual bit overlap in each study. The seed is visible after generation and the resulting files are local. Keep private captures separate from public source. The CLI returns 0 for a passing experiment, 1 for a failed comparison and 2 for review or a usage error. Offline review requires the matching engine and checks consistency. It cannot establish authenticity or approve a source tree.

Read `cat-sites.json` and `j-sites.json` for host AST identities, typed arguments, source offsets and the configuration digest. Read `cat3.patch` and `j1.patch` for the resulting changes on these snapshots. The complete list of actual variants, object hashes and build commands is in `build.json`. In each platform directory, clean `.out` files preserve full output. A suffix `t` marks diagnostic builds. Their `.err` rows encode site index, route (N original, C custom path, F fallback), input word and returned length. The selected caller must execute the custom path, retain the original input bits and reproduce the clean application's output. Search is limited to decimal printing. Earlier PVE work had already edited these TOML sites manually.

## Use the narrow C formatter

[Choose a numeric contract for your caller](profiles/README.md) if your application also depends on rounding modes or conversion side effects.

Copy [cformat.h](cformat.h), [lua_decimal_format.h](../lua/extended/lua_decimal_format.h) and the [PVE license](../../LICENSE) together. The header offers `pve_c_snprintf` for a valid C call. Supply one finite double, optional integer stars, a dot radix and nearest rounding. Flags `+- 0#`, signed width, negative precision as omitted, and widths and precisions up to 99 are supported for `f F e E g G`. For example, `pve_c_snprintf(buf, sizeof buf, "%+0*.*F", -14, 2, x)` left-aligns with two fractional digits. Zero capacity may use a null pointer. The returned length excludes the NUL and counts the full output even on truncation. Arguments are evaluated once.

The generated typed adapters use the same renderer and pass unhandled values to the original API. The standalone variadic wrapper sends unsupported valid calls to `vsnprintf`. Dynamic format strings, mismatched argument types, macros, indirect calls and arbitrary variadic lists need manual review. The scanner is for these reviewed units, with a Linux AST and a comparison to active qcc source lines. It does not prove all target bindings. A generated `printf` wrapper may also preserve static surrounding text and one preceding `const char *` field. No global libc replacement is made.

The exact decimal path preserves incoming errno, rounding mode and exception flags. QNX native formatting often raises additional exceptions such as inexact. Review any application that observes these changes. Directed rounding, nonfinite values, long double, hexadecimal formats and larger fields remain native. Bare hexadecimal outputs are compared by represented bits. Explicit hexadecimal precision is checked for unchanged output only. A synthetic comma tests the guard. No installed comma locale is required. The separate native reader inventory reports end positions, errno, ERANGE and exception flags without changing `strtod`. This exercise makes no timing, thread-safety or hardware claim.

PVE wrote the original adapter, probes, tests and generated input recipes in this directory. The decimal engine is the unchanged V11 helper. The upstream programs retain their own licenses. Generated edits are marked in the patch and must travel with both PVE headers and license notices.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Support matrix](../../guide/support.md)
