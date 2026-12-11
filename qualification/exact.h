/* PVE decimal conversion. Fixed storage, integer arithmetic, nearest/even only.
   libc remains the authority for token boundaries, errno and FP exception flags. */
#ifndef PVE_EXACT_H
#define PVE_EXACT_H
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <locale.h>
#include <fenv.h>
#include <errno.h>
#include <float.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 && FLT_RADIX==2,"requires binary64");
#define PVE_LIMBS 144
typedef struct { uint32_t limb[PVE_LIMBS]; unsigned n; } pve_uint;
static inline int pve_digit(char c) { return c>='0' && c<='9'; }
static inline int pve_times(pve_uint *a,unsigned m,unsigned plus) {
    uint64_t carry=plus;
    for (unsigned i=0;i<a->n;i++) {
        uint64_t v=(uint64_t)a->limb[i]*m+carry;
        a->limb[i]=(uint32_t)v; carry=v>>32;
    }
    if (carry) { if (a->n==PVE_LIMBS) return 0; a->limb[a->n++]=(uint32_t)carry; }
    return 1;
}
static inline int pve_left(pve_uint *a,unsigned shift) {
    if (!a->n || !shift) return 1;
    unsigned words=shift/32, tail=shift%32;
    if (a->n+words+(tail!=0)>PVE_LIMBS) return 0;
    memmove(a->limb+words,a->limb,a->n*sizeof(uint32_t));
    memset(a->limb,0,words*sizeof(uint32_t)); a->n+=words;
    return !tail || pve_times(a,1u<<tail,0);
}
static inline int pve_order(const pve_uint *a,const pve_uint *b) {
    if (a->n!=b->n) return a->n>b->n?1:-1;
    for (unsigned i=a->n;i>0;i--) if (a->limb[i-1]!=b->limb[i-1]) return a->limb[i-1]>b->limb[i-1]?1:-1;
    return 0;
}
static inline void pve_minus(pve_uint *a,const pve_uint *b) {
    uint64_t borrow=0;
    for (unsigned i=0;i<a->n;i++) {
        uint64_t x=a->limb[i], y=borrow+(uint64_t)(i<b->n?b->limb[i]:0);
        a->limb[i]=(uint32_t)(x-y); borrow=x<y;
    }
    while (a->n && !a->limb[a->n-1]) a->n--;
}
static inline int pve_width(const pve_uint *a) {
    uint32_t top=a->limb[a->n-1]; int width=(int)(a->n-1)*32;
    while (top) {++width;top>>=1;} return width;
}
static inline int pve_decimal_word(const char *s,const char *end,uint64_t *out) {
    if (end-s>1500) return 0;
    while (s!=end && strchr(" \t\n\r\v\f",*s)) ++s;
    int negative=s!=end && *s=='-';
    if (s!=end && (*s=='-' || *s=='+')) ++s;
    pve_uint a={{0},0}, b={{1},1};
    int dot=0,digits=0,significant=0,fraction=0,exponent=0;
    while (s!=end) {
        if (!dot && *s=='.') {dot=1;++s;continue;}
        if (!pve_digit(*s)) break;
        if (++digits>800 || !pve_times(&a,10,(unsigned)(*s-'0'))) return 0;
        if (a.n) ++significant;
        fraction+=dot; ++s;
    }
    if (!digits) return 0;
    if (s!=end && (*s=='E'||*s=='e')) {
        ++s; int minus=s!=end && *s=='-';
        if (s!=end && (*s=='+'||*s=='-')) ++s;
        if (s==end || !pve_digit(*s)) return 0;
        while (s!=end && pve_digit(*s)) {
            if (exponent<10000) exponent=exponent*10+(*s-'0');
            ++s;
        }
        if (minus) exponent=-exponent;
    }
    if (s!=end) return 0;
    uint64_t sign=(uint64_t)negative<<63;
    int power=exponent-fraction, order=significant-1+power;
    if (!a.n || order < -324) {*out=sign;return 1;}
    if (order>308) {*out=sign|UINT64_C(0x7ff0000000000000);return 1;}
    /* value = (a/b) * 2^power; powers of five stay in the integer ratio. */
    int fives=abs(power);
    pve_uint *factor=power>=0?&a:&b;
    while (fives>=12) {if (!pve_times(factor,244140625,0)) return 0; fives-=12;}
    while (fives--) if (!pve_times(factor,5,0)) return 0;
    int d=pve_width(&a)-pve_width(&b);
    pve_uint t=d>=0?b:a;
    if (!pve_left(&t,(unsigned)abs(d))) return 0;
    int e=d+power-((d>=0?pve_order(&a,&t):pve_order(&t,&b))<0);
    if (e>1023) {*out=sign|UINT64_C(0x7ff0000000000000);return 1;}
    int shift=power+52-(e< -1022?-1022:e);
    if (!pve_left(shift>=0?&a:&b,(unsigned)abs(shift))) return 0;
    int top=pve_width(&a)-pve_width(&b);
    if (top>53) return 0;
    uint64_t q=0;
    for (int i=top;i>=0;i--) {
        t=b;if (!pve_left(&t,(unsigned)i)) return 0;
        if (pve_order(&a,&t)>=0) {pve_minus(&a,&t);q|=UINT64_C(1)<<i;}
    }
    if (!pve_left(&a,1)) return 0;
    int cmp=pve_order(&a,&b);
    if (cmp>0 || (!cmp && (q&1))) ++q;
    if (e < -1022) {*out=sign|q;return 1;}
    if (q==(UINT64_C(1)<<53)) {++e;q>>=1;}
    *out=sign|((uint64_t)(e+1023)<<52)|(q- (UINT64_C(1)<<52));
    return 1;
}
static inline double pve_finish_decimal(const char *s,const char *end,double value) {
    int saved=errno;
    uint64_t word;
    if (fegetround()==FE_TONEAREST && !strcmp(localeconv()->decimal_point,".") &&
        pve_decimal_word(s,end,&word)) memcpy(&value,&word,sizeof word);
    errno=saved;return value;
}
static inline double pve_exact(const char *s,char **endptr) {
    char *end;
    double value=strtod(s,&end);
    if (endptr) *endptr=end;
    return pve_finish_decimal(s,end,value);
}
#endif
