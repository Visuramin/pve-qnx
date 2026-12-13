# Four rounding modes in explicit C profiles

A parser that rounds to the nearest representable value in every mode can turn a downward bound into an upper bound. A second problem is easier to miss. The strings `-` and `-0` have different conversion outcomes. The former consumes no characters and must return positive zero in the chosen contract. The latter consumes both characters and yields negative zero.

The two optional headers implement a bounded policy. Existing PVE transformations stay on their previous contracts. Select a profile only if its behavior matches the caller. The consumer owns the decision to treat a range error as a rejection.

## Run a local check

From the source root in a Linux development environment with Clang 17, C11 headers and libm, run the following command.

```sh
python3 -B -m unittest discover -s tests -p test_directed14.py -v
```

Expect a single passed test. A skip means the compiler was not found. This compiles a temporary executable and checks a decimal midpoint, invalid input, signed zero, fixed and hexadecimal strings, capacity zero, truncation and argument evaluation. It never starts a QNX target.

## Decimal input

Include `directed.h` with both this directory and `qualification` on the include path. Use `pve_directed_strtod(text, &end)` or `pve_directed_read(text, &end, &handled)` to inspect the selected path.

* Require IEEE binary64, the C locale, a fixed locale during the call and masked floating exceptions. Supported modes are nearest with ties to even, downward, upward and toward zero.
* Use one native conversion to establish the consumed prefix, `errno` and exception flags. Recompute the number with fixed-storage integer arithmetic. A corrected finite value can coexist with a native `ERANGE`. Check the caller's rejection rule separately. This profile does not synthesize equivalent exceptions across platforms.
* A decimal prefix up to 4,096 bytes includes any leading whitespace and exponent. Only the first 800 significant digits and whether the remaining digits contain a nonzero digit are needed. All binary64 midpoint boundaries fit within 768 significant digits. Reaching a boundary exactly and crossing it by one trailing digit produce different rounding decisions.
* On no conversion, return positive zero and leave the pointer at the start. Preserve signed zero for actual conversions. Hexadecimal, NaN, infinity, oversized and unrecognized consumed prefixes remain native. The optional flag distinguishes these paths from the integer conversion.
* Keep the legacy method when native value identity or native underflow classification itself is the contract.

## Bounded output

Include `directed_format.h` with `guide/cformat`, `guide/cformat/profiles` and `guide/lua/extended` on the include path. The function `pve_directed_snprintf` requires a valid C call and exactly one finite double conversion. It accepts `f F e E g G a A`, flags, fixed or star width and precision. The absolute width and effective precision must be at most 99. Negative width selects left alignment. Negative precision selects the format default. For hexadecimal text the leading digit is 0 for subnormal magnitudes and 1 for normal values before rounding. A carry can produce a leading 2 with the same exponent. Other native spellings may be numerically equivalent.

At capacities from 0 through 1,024 the profile obtains native error and exception behavior with one scratch conversion. The return length and truncated text reflect the exact result on successful conversion. A negative native return is propagated. This design uses additional stack space. Larger capacities, unsupported widths or precisions, multiple conversions, literal prefixes or suffixes, long double, nonfinite values and unrecognized formats are delegated intact. It never implements a second stream write. There is no stream adaptation, locale emulation or real-time latency guarantee.

## Inspect a direct call

To check a literal decimal `snprintf` in an isolated reviewed C11 project, load the licensed QNX SDP environment alongside Clang 17. The inspector checks Linux AST types and the active source lines from both preprocessors. It reads the containing directory for file digests. The following command is a template. Substitute a reviewed file with a simple basename and local includes.

```sh
python3 -B guide/cformat/profiles/recommend.py --reviewed-file path/to/report.c
```

A direct `snprintf(out, 32, "%.4f", v)` with `double v` can receive a PLAN and exit 0. A dynamic format requires REVIEW and exit 13. The inspector suggests only the decimal subset supported by the existing literal analyzer. It leaves hexadecimal use to explicit review. Inspect dependencies and runtime bounds before any edit. Neither outcome authorizes export or proves target behavior. The command produces no patch and never runs the application.

For rollback, preserve the original tree and original build flags. Make an independent copy before adding an include or switching a call. Rebuild the original without the new include paths to restore it. Do not discard an edited user tree.
