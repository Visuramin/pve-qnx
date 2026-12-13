/* MIT. Exercise the public checked interface and observe the actual libc call. */
#include <stdlib.h>
#include <stdio.h>
#include <fenv.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>

static int calls, native_error, native_flags;
static double actual;
static char *native_end;
static double observe(const char *s, char **end) {
    actual = strtod(s, end);
    native_error = errno;
    native_flags = fetestexcept(FE_ALL_EXCEPT);
    native_end = *end;
    ++calls;
    errno = native_error;
    return actual;
}
#define strtod observe
#include "decimal15.h"
#undef strtod

static int check(const char *s, int mode, int method, int want_status, uint64_t bits) {
    if (fesetround(mode) || feclearexcept(FE_ALL_EXCEPT) ||
        feraiseexcept(FE_INVALID)) return 1;
    pve15_result r;
    calls = 0;
    errno = EDOM;
    int status = pve15_decimal(s, PVE15_SAME_CALL, method, &r);
    if (status != want_status || calls != 1) return 2;
    if (r.error != native_error || errno != native_error ||
        native_flags != r.flags || r.flags != fetestexcept(FE_ALL_EXCEPT) ||
        !(r.flags & FE_INVALID) || r.mode != mode || r.end != native_end ||
        memcmp(&r.native, &actual, sizeof actual)) return 3;
    if (status == PVE15_NATIVE)
        return memcmp(&r.value, &r.native, sizeof r.value) ? 4 : 0;
    if (memcmp(&r.value, &bits, sizeof bits)) return 5;
    return 0;
}
int main(void) {
    const int modes[] = {FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO};
    const char *tie = "1.00000000000000011102230246251565404236316680908203125!";
    pve15_result dest;
    memset(&dest, 0, sizeof dest);
    dest.flags = 73;
    errno = EDOM;
    if (pve15_decimal("1", PVE15_REQUIRE_REPLAY, PVE15_PRECISE, &dest) ||
        pve15_decimal("1", PVE15_SAME_CALL, 0, &dest) ||
        pve15_decimal(NULL, PVE15_SAME_CALL, PVE15_PRECISE, &dest) ||
        pve15_decimal("1", PVE15_SAME_CALL, PVE15_PRECISE, NULL) ||
        dest.flags != 73 || calls || errno != EDOM) return 6;
    for (int m = 0; m < 4; ++m) {
        for (int a = 1; a <= 2; ++a) {
            int fast = !m && a == PVE15_TRY_SHORT;
#if !defined(__SIZEOF_INT128__) || !(defined(__GNUC__) || defined(__clang__))
            fast = 0;
#endif
            if (check(tie,modes[m],a,PVE15_FULL,UINT64_C(0x3ff0000000000000)+(m==2)) ||
                check("-",modes[m],a,PVE15_NO_DIGITS,0) ||
                check("-0.0",modes[m],a,fast?PVE15_SHORT:PVE15_FULL,UINT64_C(1)<<63) ||
                check("0x1.8p+3",modes[m],a,PVE15_NATIVE,0) ||
                check("1e-999",modes[m],a,PVE15_FULL,m==2)) return 7;
        }
    }
    puts("40 single-call checks and 4 early refusals passed");
    return 0;
}
