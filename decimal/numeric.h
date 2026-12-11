/* Bounded decimal-to-nearest-binary64 correction. Always retain libc's end pointer. */
#ifndef PVE_NUMERIC_H
#define PVE_NUMERIC_H
#include <errno.h>
#include <fenv.h>
#include <float.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <locale.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 && FLT_RADIX==2,
               "PVE decimal requires IEEE binary64");

typedef struct { uint32_t word[32]; unsigned used; } pve_integer;
static _Thread_local unsigned pve_decimal_reviews;
static inline pve_integer pve_u64(uint64_t n)
{
    pve_integer r={{(uint32_t)n,(uint32_t)(n>>32)},(n>>32)?2u:1u};
    return r;
}
static inline int pve_mul_add(pve_integer *v,unsigned m,unsigned a)
{
    uint64_t carry=a;
    for (unsigned i=0;i<v->used;++i) {
        uint64_t t=(uint64_t)v->word[i]*m+carry;
        v->word[i]=(uint32_t)t; carry=t>>32;
    }
    if (carry) {
        if (v->used==32) return 0;
        v->word[v->used++]=(uint32_t)carry;
    }
    return 1;
}
static inline int pve_compare(const pve_integer *a,const pve_integer *b)
{
    if (a->used!=b->used) return a->used>b->used?1:-1;
    for (unsigned i=a->used;i>0;--i)
        if (a->word[i-1]!=b->word[i-1]) return a->word[i-1]>b->word[i-1]?1:-1;
    return 0;
}
static inline int pve_decimal_token(const char *s,const char *end,pve_integer *n,int *power)
{
    if (s==end || end-s>90) return 0;
    if (*s=='-') ++s;
    if (s==end || *s<'0' || *s>'9') return 0;
    int digits=0,fraction=0,dot=0;
    uint64_t compact=0;
    for (;s<end;++s) {
        if (*s=='.' && !dot) { dot=1; continue; }
        if (*s<'0' || *s>'9') break;
        if (++digits>80) return 0;
        unsigned digit=(unsigned)(*s-'0');
        if (digits<=19) compact=compact*10+digit;
        else {
            if (digits==20) *n=pve_u64(compact);
            if (!pve_mul_add(n,10,digit)) return 0;
        }
        if (dot) ++fraction;
    }
    if (dot && !fraction) return 0;
    int e=0, negative=0;
    if (s<end && (*s=='e' || *s=='E')) {
        ++s;
        if (s<end && (*s=='-' || *s=='+')) {negative=*s=='-';++s;}
        if (s==end) return 0;
        for (;s<end;++s) {
            if (*s<'0'||*s>'9'||e>100) return 0;
            e=e*10+(*s-'0');
        }
    }
    if (digits<=19) *n=pve_u64(compact);
    *power=(negative?-e:e)-fraction;
    return s==end && *power>=-100 && *power<=100;
}
/* Compare N * 10^k with M * 2^e. Bound failures return to libc. */
static inline int pve_shift_words(pve_integer *n,unsigned bits)
{
    unsigned words=bits/32, tail=bits%32;
    if (words>=32 || n->used>32-words) return 0;
    if (n->used==1 && n->word[0]==0) return 1;
    if (tail && !pve_mul_add(n,UINT32_C(1)<<tail,0)) return 0;
    if (n->used>32-words) return 0;
    if (words) {
        memmove(n->word+words,n->word,n->used*sizeof(n->word[0]));
        memset(n->word,0,words*sizeof(n->word[0]));
        n->used+=words;
    }
    return 1;
}

static inline int pve_midpoint(const pve_integer *input,int k,uint64_t m,int e,int *order)
{
#if defined(__SIZEOF_INT128__)
    /* Common JSON midpoints fit in two machine words. Check the shift
       before forming the exact cross-products. */
    static const uint64_t ten[]={1,10,100,1000,10000,100000,1000000,10000000,
        100000000,1000000000,UINT64_C(10000000000),UINT64_C(100000000000),
        UINT64_C(1000000000000),UINT64_C(10000000000000),UINT64_C(100000000000000),
        UINT64_C(1000000000000000),UINT64_C(10000000000000000),
        UINT64_C(100000000000000000),UINT64_C(1000000000000000000)};
    if (input->used<=2 && k>=-18 && k<=0 && e<=0 && e>=-64) {
        uint64_t coefficient=input->word[0];
        if (input->used==2) coefficient|=(uint64_t)input->word[1]<<32;
        __uint128_t left=(__uint128_t)coefficient<<-e;
        __uint128_t right=(__uint128_t)m*ten[-k];
        *order=(left>right)-(left<right);
        return 1;
    }
#endif
    pve_integer n=*input;
    pve_integer rhs=pve_u64(m);
    pve_integer *decimal=k>0?&n:&rhs, *binary=e>0?&rhs:&n;
    int tens=abs(k),twos=abs(e);
    while (tens>=9) { if (!pve_mul_add(decimal,1000000000u,0)) return 0; tens-=9; }
    while (tens--) if (!pve_mul_add(decimal,10,0)) return 0;
    if (!pve_shift_words(binary,(unsigned)twos)) return 0;
    *order=pve_compare(&n,&rhs);
    return 1;
}
static inline double pve_nearest(const char *s,char **endptr)
{
    char *end; double original=strtod(s,&end);
    const int saved=errno;
    if (endptr) *endptr=end;
    uint64_t raw;
    memcpy(&raw,&original,sizeof raw);
    uint64_t sign=raw>>63, bits=raw&UINT64_C(0x7fffffffffffffff);
    pve_integer n;int power;
    if (!bits) {errno=saved;return original;}
    if (((bits>>52)&2047)==2047 || fegetround()!=FE_TONEAREST ||
        strcmp(localeconv()->decimal_point,".") || !pve_decimal_token(s,end,&n,&power)) {
        ++pve_decimal_reviews;errno=saved;return original;
    }
    /* Both operands are exactly representable. One hardware operation rounds once. */
    if (n.used<=2 && power>=-15 && power<=15) {
        uint64_t value=n.word[0] | ((uint64_t)n.word[1]<<32);
        if (value<=(UINT64_C(1)<<53)) {
            static const double ten[]={1,1e1,1e2,1e3,1e4,1e5,1e6,1e7,1e8,1e9,1e10,1e11,1e12,1e13,1e14,1e15};
            double v=power<0?(double)value/ten[-power]:(double)value*ten[power];
            errno=saved;return sign?-v:v;
        }
    }
    for (int attempt=0;attempt<3;++attempt) {
        unsigned exponent=(unsigned)(bits>>52);
        if (exponent<=1 || exponent>=2046) break;
        uint64_t mant=(bits&UINT64_C(0xfffffffffffff))+(UINT64_C(1)<<52);
        int e=(int)exponent-1075,lo,hi;
        int power_of_two=mant==(UINT64_C(1)<<52);
        uint64_t lower=power_of_two?4*mant-1:2*mant-1;
        if (!pve_midpoint(&n,power,lower,e-(power_of_two?2:1),&lo) ||
            !pve_midpoint(&n,power,2*mant+1,e-1,&hi)) break;
        if (lo<0 || (lo==0 && (bits&1))) {--bits;continue;}
        if (hi>0 || (hi==0 && (bits&1))) {++bits;continue;}
        raw=(sign<<63)|bits;
        double result;memcpy(&result,&raw,sizeof result);
        errno=saved;return result;
    }
    ++pve_decimal_reviews;errno=saved;return original;
}
static inline double pve_wide(const char *s,char **endptr)
{
    char *end,*wide_end;
    double original=strtod(s,&end);
    int saved=errno;
    if (endptr) *endptr=end;
    pve_integer n;int power;
    if (fegetround()!=FE_TONEAREST || strcmp(localeconv()->decimal_point,".") ||
        !pve_decimal_token(s,end,&n,&power)) {
        ++pve_decimal_reviews;errno=saved;return original;
    }
    double value=(double)strtold(s,&wide_end);
    errno=saved;return wide_end==end?value:original;
}
#endif
