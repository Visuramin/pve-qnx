/* MIT. Full, NUL-terminated cJSON number temporary only.
   For projects requiring native floating exceptions, retain the prior path. */
#ifndef PVE_SHORT_H
#define PVE_SHORT_H
#include "numeric_rc3.h"

static inline int pve_short_word(const char *s, const char **stop, uint64_t *out) {
#if defined(__SIZEOF_INT128__) && (defined(__GNUC__) || defined(__clang__))
    static const uint64_t fives[] = {
        1,5,25,125,625,3125,15625,78125,390625,1953125,9765625,48828125,
        244140625,1220703125,6103515625,30517578125,152587890625,762939453125,
        3814697265625,19073486328125,95367431640625,476837158203125,
        2384185791015625,11920928955078125,59604644775390625,298023223876953125,
        1490116119384765625,7450580596923828125
    };
    const char *begin=s;
    int neg=*s=='-';
    s+=neg;
    if (*s<'0' || *s>'9') return 0;
    uint64_t n=0;
    int digits=0, dot=0, fraction=0;
    for (;;) {
        if (*s=='.' && !dot) { dot=1; ++s; continue; }
        if (*s<'0'||*s>'9') break;
        if (++digits>19) return 0;
        n=n*10+(unsigned)(*s-'0');
        fraction+=dot;
        ++s;
    }
    if (dot && !fraction) return 0;
    int k=0;
    if (*s=='e' || *s=='E') {
        ++s;
        int minus=*s=='-';
        if (*s=='-' || *s=='+') ++s;
        if (*s<'0' || *s>'9') return 0;
        do {
            if (k>100 || s-begin>89) return 0;
            k=10*k+(*s++-'0');
        } while (*s>='0' && *s<='9');
        if (minus) k=-k;
    }
    k-=fraction;
    if (*s || k < -27 || k > 27) return 0;
    uint64_t d=1;
    if (k<0) d=fives[-k];
    else if (k>0 && __builtin_mul_overflow(n,fives[k],&n)) return 0;
    *stop=s;
    *out=(uint64_t)neg<<63;
    if (!n) return 1;
    /* Exact value = n/d * 2^k with 64-bit n,d. Determine floor(log2(n/d))
       before rescaling to a 53-bit significand. The dividend is then
       strictly smaller than 2^53 * d <= 2^116 for nonnegative shifts. */
    int e=__builtin_clzll(d)-__builtin_clzll(n);
    if (e>=0 ? n < (d<<e) : (n<<-e) < d) --e;
    int shift=52-e;
    __uint128_t a=n;
    if (shift>0) a<<=shift;
    else d<<=-shift;
    uint64_t q=(uint64_t)(a/d);
    uint64_t r=(uint64_t)(a%d);
    if (r>d-r || (r==d-r && (q&1))) ++q;
    /* Carry into the exponent naturally when q rounds to 2^53. */
    *out |= ((uint64_t)(e+k+1022)<<52) + q;
    return 1;
#else
    (void)s; (void)stop; (void)out;
    return 0;
#endif
}

static inline double pve_json_number(const char *s, char **endptr) {
    int saved=errno;
    const char *stop;
    uint64_t bits;
    if (fegetround()==FE_TONEAREST && !strcmp(localeconv()->decimal_point,".")
        && pve_short_word(s,&stop,&bits)) {
        double x;
        memcpy(&x,&bits,sizeof x);
        if (endptr) *endptr=(char *)stop;
        errno=saved;
        return x;
    }
    errno=saved;
    return pve_nearest(s,endptr);
}
#endif
