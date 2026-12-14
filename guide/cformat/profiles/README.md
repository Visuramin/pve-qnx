# Choosing a numeric contract

These are opt-in adapters for reviewed C11 callers on x86-64 Linux and QNX 8.
Use IEEE binary64 and masked exceptions. Keep the C locale fixed throughout.
Keep the default application unchanged until its caller contract has been reviewed.
Use the [PVE license](../../../LICENSE) with these headers.

Run the small host check from the source root on Linux with Clang 17.

```sh
python3 -B -m unittest discover -s tests -p test_profiles13.py -v
```

## Does the caller read exception flags after formatting?

Include [effects.h](effects.h) and add this directory, its parent and
[the decimal engine directory](../../lua/extended/) to the include path.

```c
char line[32];
int n = pve_effect_snprintf(line, sizeof line, "%+*.*g", -16, 8, value);
if (n < 0) return FORMAT_ERROR;
if ((size_t)n >= sizeof line) return TRUNCATED;
if (fetestexcept(FE_INEXACT)) record_inexact();
```

* Choose the existing `pve_c_snprintf` for exact text with the incoming environment.
* Choose `pve_effect_snprintf` only when you need the floating-point flags and
  `errno` from the same native call. It computes exact text and calls native `vsnprintf` once into scratch
  storage with the actual capacity. The caller evaluates its arguments once. There is
  no second stream write and no synthetic flag adjustment. This costs time and stack.
* Request manual review for a custom flag policy or a caller requiring native byte
  counts even when corrected text has a different length.

The second profile supports capacities 0 through 512 and one finite double in
`f F e E g G` with nearest rounding. It inherits the [C adapter's](../README.md)
flag and star rules, with width and precision limited to 99. A negative precision
omits precision. Only zero capacity allows a null destination. A negative native
return is propagated. Storage contents on error are outside this contract.
Other valid formats and larger capacities pass through the native implementation.
Review dynamic or indirect calls, streams, argument types and Lua separately.
The host checks above use self-contained inputs. For additional contracts see
[directed rounding](DIRECTED.md) and [a single conversion receipt](DECIMAL15.md).

## Does the caller need directed rounding for a tiny prefix?

[tiny.h](tiny.h) offers `pve_tiny_strtod(s, &end, &handled)`. Native `strtod`
determines the end pointer, range error and flags once. The adapter only changes
an unambiguously nonzero decimal magnitude below 10^-324 with a consumed prefix
of at most 1,500 bytes. This magnitude is below half the smallest positive
subnormal. The result is signed zero unless the rounding direction takes the
value away from zero. In that case, the result is the smallest subnormal with
the input’s sign. A zero `handled` flag indicates native fallback. The flag
cannot establish whether a different input would round correctly.

## Does the application parse complete decimal tokens?

For the reviewed cJSON parse_number temporary, include
[short.h](../../../decimal/short.h) with [numeric_rc3.h](../../../decimal/numeric_rc3.h)
and call `pve_json_number` at the existing conversion site only. This is a complete
NUL-terminated token interface. The parser remains responsible for JSON syntax.
Short conversions preserve incoming errno and flags. Callers requiring the native
exceptions must keep their existing implementation. No general strtod replacement
or automatic project rewrite is provided.

The direct path requires nearest rounding, up to 19 coefficient digits and a
decimal power k between -27 and 27 after allowing for the fractional digits.
Write the magnitude as (n/d) times 2^k by multiplying the numerator or denominator
by a power of five. Both must fit in 64 bits. The rescaled dividend fits in
128 bits because it is below 2^53 times d. Divide exactly, compare the remainder
to its complement and break ties using the final bit. Zero retains its sign.
Nonzero results in these bounds are normal. Unsupported compilers, overflow,
partial tokens and other modes use the existing guarded path.

## Can several translation units share the same correction?

For a reviewed application already using [exact.h](../../../qualification/exact.h),
place [shared_exact.h](../../../decimal/shared_exact.h) beside that header. Include
`shared_exact.h` in each caller and define `PVE_EXACT_IMPLEMENTATION` before the
include in exactly one translation unit. At the reviewed sites use
`pve_shared_decimal` with the same arguments. Do a full rebuild and compare the
complete application output before using this change. This arrangement reduces
duplicate code in the four-unit archive. It makes no broader runtime promise.

---

[PVE](../../../README.md) · [Codelab](../../../CODELAB_EN.md) · [Support matrix](../../../guide/support.md)
