/* MIT. See LICENSE. Bounded single-decimal snprintf with native side effects.
   Requires the C locale, masked exceptions, binary64 and a valid C format.
   Native scratch conversion is deliberately retained. No I/O is repeated. */
#ifndef PVE_EFFECTS_H
#define PVE_EFFECTS_H
#include "cformat.h"

static inline int pve_effect_snprintf(char *out, size_t cap, const char *form, ...) {
    va_list args;
    va_start(args, form);
    int n = -1;
    char exact[PVE_C_BYTES], scratch[512];
    const char *s = form;
    if (*s == '%' && cap <= sizeof scratch) {
        ++s;
        s += strspn(s, "+- 0#");
        int w = *s == '*', p = 0;
        s += w ? 1 : strspn(s, "0123456789");
        if (*s == '.') {
            ++s;
            p = *s == '*';
            s += p ? 1 : strspn(s, "0123456789");
        }
        if (*s && !s[1] && strchr("fFeEgG", *s)) {
            va_list copy;
            va_copy(copy, args);
            int width = w ? va_arg(copy, int) : 0;
            int precision = p ? va_arg(copy, int) : 0;
            double value = va_arg(copy, double);
            va_end(copy);
            n = pve_c_try(exact, sizeof exact, form, width, precision, value);
        }
    }
    /* No unknown argument list is inspected. In particular a %n executes
       exactly once, on the unchanged native path. */
    if (n < 0) n = vsnprintf(out, cap, form, args);
    else {
        int native = vsnprintf(out ? scratch : NULL, cap, form, args);
        int saved = errno;
        if (native < 0) n = native;
        else if (cap) {
            size_t bytes = (size_t)n < cap ? (size_t)n : cap - 1;
            memcpy(out, exact, bytes);
            out[bytes] = '\0';
        }
        errno = saved;
    }
    va_end(args);
    return n;
}
#endif
