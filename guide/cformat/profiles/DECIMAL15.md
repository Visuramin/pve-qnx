# Read the native and corrected values in one call

Use this opt-in API when you need a correctly rounded binary64 value for a
supported decimal input and the native status from the same conversion. A second
call to compare `errno` or floating-point flags can give a different answer
on the measured QNX 8.0.0 x86-64 guest. The two values in a receipt come
from one call to the platform's `strtod` and an integer calculation over the
consumed prefix.

Run the smoke test from the repository root on Linux with Bash, Clang 17, C11 headers, and libm. Use a fresh directory so a failed build cannot leave you running a previous executable.

~~~sh
(
    set -e
    trial=$(mktemp -d)
    clang-17 -std=c11 -O2 -Iqualification -Idecimal \
        guide/cformat/profiles/check_decimal15.c -lm -o "$trial/pve-decimal15"
    "$trial/pve-decimal15"
)
~~~

Expect `40 single-call checks and 4 early refusals passed`.

For a separate C file, add `-Iguide/cformat/profiles` as well as the two
include directories above. Keep `decimal15.h`, `directed.h`,
`qualification/exact.h`, `decimal/short.h` and `decimal/numeric_rc3.h`
together with the license.

~~~c
#include "decimal15.h"

int measurement(const char *input, double *value, int *native_flags) {
    pve15_result r;
    enum pve15_status s = pve15_decimal(input, PVE15_SAME_CALL,
                                       PVE15_TRY_SHORT, &r);
    if (s != PVE15_FULL && s != PVE15_SHORT) return 0;
    if (*r.end != '\0' || r.error == ERANGE) return 0;
    *value = r.value;
    *native_flags = r.flags;
    return 1;
}
~~~

The example uses a policy that rejects any native range error. Set
`errno = 0` before calling `measurement` if your application distinguishes
a new range error from a previous one. The receipt preserves the actual
post-call `errno`, including an existing error that libc left unchanged.

| Result | How to use it |
|---|---|
| `PVE15_FULL` | A supported decimal prefix was rounded with the full integer method. Check the suffix if your application requires the entire numeric token to be consumed. |
| `PVE15_SHORT` | A complete decimal qualified for the nearest-mode integer shortcut. |
| `PVE15_NO_DIGITS` | No conversion. The end pointer equals the original input, and the corrected value is positive zero. Reject the token. |
| `PVE15_NATIVE` | The native value and end pointer are available. No decimal correction is claimed. |
| `PVE15_REVIEW` | Do not read the output. The function leaves it untouched. An unsupported policy, missing pointer or unknown method returns before calling libc. An unexpected effect after conversion also stops the receipt. |

`PVE15_PRECISE` always uses the full path for supported decimal input.
`PVE15_TRY_SHORT` tries exact short arithmetic first, then falls back to
the same full path. Neither choice changes PVE's automatic repair defaults.
If your application requires separate calls to produce identical native effects,
`PVE15_REQUIRE_REPLAY` returns `PVE15_REVIEW`. The API cannot guarantee repeatability.

## Contract and limits

Use a valid NUL-terminated input, IEEE binary64, a C numeric locale, disabled
exception traps, and the four standard rounding modes. Compile with normal
floating-point semantics. Keep the locale stable for the duration of the
call. The corrected prefix is limited to 4,096 bytes. The helper relies on
the platform to find the end of the token. A hexadecimal number, non-finite
value or unsupported prefix can still produce a native receipt.

`native`, `error`, `flags` and `end` describe libc's decision. `flags`
contains the full observed status, including flags already set on entry.
`mode` records the rounding mode. `value` is the result the caller can use
under the returned status. A corrected finite result can coexist with a
native range error. The application owns this policy decision.

There is no speed guarantee, field deployment claim or promise of identical
native effects across independent calls. The API does not clear flags to
make distinct conversions look equivalent.

---

[PVE](../../../README.md) · [Codelab](../../../CODELAB_EN.md) · [Support matrix](../../../guide/support.md)
