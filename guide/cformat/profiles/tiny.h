/* MIT. See LICENSE. Only replaces provably tiny, nonzero decimal results.
   libc decides consumption, errno, and exception flags, including underflow.
   The caller can distinguish a declined input using the handled output. */
#ifndef PVE_TINY_H
#define PVE_TINY_H
#include <errno.h>
#include <fenv.h>
#include <float.h>
#include <locale.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MIN_EXP==-1021
               && FLT_RADIX==2, "requires IEEE binary64");

static inline int pve_tiny_word(const char *s, const char *end, int mode, uint64_t *out) {
    if (end==s || end-s>1500) return 0;
    while (s!=end && strchr(" \t\r\n\v\f",*s)) ++s;
    int neg=s!=end && *s=='-';
    if (s!=end && (*s=='-' || *s=='+')) ++s;
    int significant=0, fraction=0, point=0;
    while (s!=end) {
        if (!point && *s=='.') { ++s; point=1; continue; }
        if (*s<'0' || *s>'9') break;
        significant += (significant!=0 || *s!='0');
        fraction+=point;
        ++s;
    }
    if (!significant) return 0;
    int exponent=0;
    if (s!=end && (*s=='e' || *s=='E')) {
        ++s;
        int minus=s!=end && *s=='-';
        if (s!=end && (*s=='-' || *s=='+')) ++s;
        if (s==end) return 0;
        while (s!=end && *s>='0' && *s<='9') {
            /* A larger magnitude can never be offset by 1500 input bytes. */
            if (exponent<10000) exponent=10*exponent+(*s-'0');
            ++s;
        }
        if (minus) exponent=-exponent;
    }
    /* 0 < magnitude < 10^-324 < 2^-1075. Round away from zero
       only for the appropriate directed mode. */
    if (s!=end || significant+exponent-fraction > -324) return 0;
    if (mode!=FE_TONEAREST && mode!=FE_UPWARD && mode!=FE_DOWNWARD && mode!=FE_TOWARDZERO)
        return 0;
    *out=((uint64_t)neg<<63) | (uint64_t)(neg ? mode==FE_DOWNWARD : mode==FE_UPWARD);
    return 1;
}

static inline double pve_tiny_strtod(const char *s, char **endptr, int *handled) {
    char *end;
    double x=strtod(s,&end);
    int saved=errno;
    uint64_t bits;
    int used=!strcmp(localeconv()->decimal_point,".") && pve_tiny_word(s,end,fegetround(),&bits);
    if (used) memcpy(&x,&bits,sizeof x);
    if (endptr) *endptr=end;
    if (handled) *handled=used;
    errno=saved;
    return x;
}
#endif
