/* MIT. Opt-in C locale, binary64, traps disabled. Never a drop-in
   repeated-call guarantee. See DECIMAL15.md for the checked interface. */
#ifndef PVE_DECIMAL15_H
#define PVE_DECIMAL15_H
#include "directed.h"
#include "short.h"

enum pve15_policy { PVE15_SAME_CALL = 1, PVE15_REQUIRE_REPLAY = 2 };
enum pve15_method { PVE15_PRECISE = 1, PVE15_TRY_SHORT = 2 };
enum pve15_status {
    PVE15_REVIEW = 0, PVE15_NATIVE = 1, PVE15_NO_DIGITS = 2,
    PVE15_FULL = 3, PVE15_SHORT = 4
};

typedef struct {
    double native, value;
    char *end;
    int error, flags, mode;
} pve15_result;

/* The native and corrected fields describe ONE invocation. In particular,
   native error classification is never inferred from the corrected number.
   Invalid requests return REVIEW before consuming any input. */
#if defined(__clang__)
__attribute__((noinline))
#elif defined(__GNUC__)
__attribute__((noinline,noclone))
#endif
static enum pve15_status pve15_decimal(const char *text, enum pve15_policy policy,
        enum pve15_method method, pve15_result *result) {
    if (!text || !result || policy != PVE15_SAME_CALL ||
        (method != PVE15_PRECISE && method != PVE15_TRY_SHORT))
        return PVE15_REVIEW;
    pve15_result r;
    r.native = strtod(text, &r.end);
    r.error = errno;
    r.flags = fetestexcept(FE_ALL_EXCEPT);
    r.mode = fegetround();
    r.value = r.native;
    enum pve15_status status = PVE15_NATIVE;
    if (!strcmp(localeconv()->decimal_point, ".") &&
        (r.mode == FE_TONEAREST || r.mode == FE_DOWNWARD ||
         r.mode == FE_UPWARD || r.mode == FE_TOWARDZERO)) {
        uint64_t bits;
        const char *stop;
        if (r.end == text) {
            r.value = 0.0;
            status = PVE15_NO_DIGITS;
        } else if (method == PVE15_TRY_SHORT && r.mode == FE_TONEAREST &&
                   *r.end == '\0' && pve_short_word(text, &stop, &bits) &&
                   stop == r.end) {
            memcpy(&r.value, &bits, sizeof bits);
            status = PVE15_SHORT;
        } else if (pve_directed_word(text, r.end, r.mode, &bits)) {
            memcpy(&r.value, &bits, sizeof bits);
            status = PVE15_FULL;
        }
    }
    /* Never hide a newly raised exception. Do not issue a receipt for an
       unverified conversion. Leave the caller's output object untouched. */
    if (fegetround() != r.mode || fetestexcept(FE_ALL_EXCEPT) != r.flags)
        status = PVE15_REVIEW;
    if (status != PVE15_REVIEW) *result = r;
    errno = r.error;
    return status;
}
#endif
