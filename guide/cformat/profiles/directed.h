/* MIT. Optional decimal-prefix replacement for IEEE binary64, C locale.
   Compile with -Iqualification. The single libc call owns endptr, errno
   and floating exceptions, even when its range classification differs. */
#ifndef PVE_DIRECTED_H
#define PVE_DIRECTED_H
#include "exact.h"
_Static_assert(DBL_MIN_EXP==-1021,"requires binary64");
static inline int pve_directed_word(const char *s,const char *end,int mode,uint64_t *bits) {
    /* A sign by itself consumes no characters and yields positive zero.
       This is distinct from the successfully converted token "-0". */
    if (end==s) { *bits=0; return 1; }
    if (end-s>4096) return 0;
    if (mode!=FE_TONEAREST && mode!=FE_DOWNWARD &&
        mode!=FE_UPWARD && mode!=FE_TOWARDZERO) return 0;
    while (s!=end && strchr(" \t\r\n\v\f",*s)) ++s;
    int neg=s!=end && *s=='-';
    if (s!=end && (*s=='-' || *s=='+')) ++s;
    int away=neg ? mode==FE_DOWNWARD : mode==FE_UPWARD;
    uint64_t sign=(uint64_t)neg<<63;
    uint64_t overflow=sign | ((mode==FE_TONEAREST || away)
             ? UINT64_C(0x7ff0000000000000) : UINT64_C(0x7fefffffffffffff));
    /* Every binary64 endpoint and halfway boundary has at most 768
       significant decimal digits (coefficient <2^54 times at most 5^1075,
       or a <=309-digit integer). Past 800 digits only equality matters.
       A discarded nonzero tail breaks a tie or an exact directed result. */
    pve_uint a={{0},0},b={{1},1};
    int dot=0,frac=0,count=0,kept=0,lost=0,sticky=0;
    while (s!=end) {
        if (!dot && *s=='.') { ++s; dot=1; continue; }
        if (!pve_digit(*s)) break;
        unsigned digit=(unsigned)(*s++-'0');
        ++count; frac+=dot;
        if (!digit && !a.n) continue;
        if (kept<800) {
            if (!pve_times(&a,10,digit)) return 0;
            ++kept;
        } else { ++lost; sticky |= digit!=0; }
    }
    if (!count) return 0;
    int exponent=0;
    if (s!=end && (*s=='e'||*s=='E')) {
        ++s;
        int minus=s!=end && *s=='-';
        if (s!=end && (*s=='+' || *s=='-')) ++s;
        if (s==end || !pve_digit(*s)) return 0;
        while (s!=end && pve_digit(*s)) {
            if (exponent<10000) exponent=10*exponent+(*s-'0');
            ++s;
        }
        if (minus) exponent=-exponent;
    }
    if (s!=end) return 0;
    if (!a.n) { *bits=sign; return 1; }
    int power=exponent-frac+lost, order=kept-1+power;
    if (order < -324) { *bits=sign|(uint64_t)away; return 1; }
    if (order > 308) { *bits=overflow; return 1; }
    /* Exact lower endpoint scaled by 2^power. */
    int n=abs(power);
    pve_uint *factor=power>=0?&a:&b;
    while (n>=12) { if (!pve_times(factor,244140625,0)) return 0; n-=12; }
    while (n--) if (!pve_times(factor,5,0)) return 0;
    int d=pve_width(&a)-pve_width(&b);
    pve_uint t=d>=0?b:a;
    if (!pve_left(&t,(unsigned)abs(d))) return 0;
    int e=d+power-((d>=0?pve_order(&a,&t):pve_order(&t,&b))<0);
    if (e>1023) { *bits=overflow; return 1; }
    if (e< -1022) e=-1022;
    int shift=power+52-e;
    if (!pve_left(shift>=0?&a:&b,(unsigned)abs(shift))) return 0;
    int top=pve_width(&a)-pve_width(&b);
    if (top>53) return 0;
    uint64_t q=0;
    for (int i=top;i>=0;--i) {
        t=b;
        if (!pve_left(&t,(unsigned)i)) return 0;
        if (pve_order(&a,&t)>=0) { pve_minus(&a,&t); q|=UINT64_C(1)<<i; }
    }
    if (mode==FE_TONEAREST) {
        if (!pve_left(&a,1)) return 0;
        int cmp=pve_order(&a,&b);
        q+=cmp>0 || (!cmp && (sticky || (q&1)));
    } else if (away && (a.n || sticky)) ++q;
    *bits=sign | (((uint64_t)(e+1022)<<52)+q);
    return 1;
}

static inline double pve_directed_read(const char *s,char **endptr,int *handled) {
    char *end;
    double value=strtod(s,&end);
    int saved=errno;
    uint64_t word;
    int used=!strcmp(localeconv()->decimal_point,".") &&
        pve_directed_word(s,end,fegetround(),&word);
    if (used) memcpy(&value,&word,sizeof word);
    if (endptr) *endptr=end;
    if (handled) *handled=used;
    errno=saved;
    return value;
}
static inline double pve_directed_strtod(const char *s,char **endptr) {
    return pve_directed_read(s,endptr,NULL);
}
#endif
