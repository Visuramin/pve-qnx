/* PVE exact binary64 fixed formatting, ASCII radix and 0 through 18 digits. */
#ifndef PVE_FIXED_H
#define PVE_FIXED_H
#include <errno.h>
#include <fenv.h>
#include <float.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <locale.h>

_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 && FLT_RADIX==2,
               "requires IEEE binary64");
enum { PVE_FIXED_CAPACITY=332, PVE_DECIMAL_LIMBS=88 };

static inline int pve_fixed(char *out, double value, unsigned precision, int mode)
{
    if (precision>18 || (mode!=FE_TONEAREST && mode!=FE_TOWARDZERO &&
                         mode!=FE_UPWARD && mode!=FE_DOWNWARD)) return 0;
    uint64_t bits;
    memcpy(&bits,&value,sizeof bits);
    unsigned negative=(unsigned)(bits>>63), exponent=(unsigned)(bits>>52)&2047u;
    uint64_t mantissa=bits&UINT64_C(0xfffffffffffff);
    char *cursor=out;
    if (negative) *cursor++='-';
    if (exponent==2047) {
        memcpy(cursor,mantissa?"nan":"inf",4);
        return 1;
    }
    int shift=exponent?(int)exponent-1075:-1074;
    if (exponent) mantissa|=UINT64_C(1)<<52;
    if (!mantissa) shift=0;

    /* Exact magnitude is an integer coefficient times 10^-scale.
       53 bits times 5^1074 uses fewer than 768 decimal digits. */
    uint32_t limbs[PVE_DECIMAL_LIMBS]={(uint32_t)(mantissa%1000000000),
                                      (uint32_t)(mantissa/1000000000)};
    unsigned used=limbs[1]?2u:1u;
    int scale=shift<0?-shift:0;
    unsigned remaining=(unsigned)(shift<0?-shift:shift);
    while (remaining) {
        unsigned chunk=remaining>(shift<0?12u:29u)?(shift<0?12u:29u):remaining;
        uint32_t factor=1;
        if (shift<0) for (unsigned j=0;j<chunk;++j) factor*=5;
        else factor=UINT32_C(1)<<chunk;
        uint64_t carry=0;
        for (unsigned j=0;j<used;++j) {
            uint64_t product=(uint64_t)limbs[j]*factor+carry;
            limbs[j]=(uint32_t)(product%1000000000);
            carry=product/1000000000;
        }
        if (carry) limbs[used++]=(uint32_t)carry;
        remaining-=chunk;
    }
    char digits[PVE_DECIMAL_LIMBS*9];
    unsigned length=0;
    for (unsigned j=used;j>0;--j) {
        uint32_t part=limbs[j-1], divisor=100000000;
        while (divisor) {
            unsigned digit=part/divisor;
            if (length || digit || divisor==1) digits[length++]=(char)('0'+digit);
            part%=divisor;
            divisor/=10;
        }
    }

    /* Drop decimal digits once, at the requested precision. Virtual leading
       zeroes matter for tiny values rounding towards either infinity. */
    int keep=(int)length-scale+(int)precision;
    int discarded=0, above_half=0, tie=0;
    if (keep<(int)length) {
        int start=keep>0?keep:0;
        for (int i=start;i<(int)length;++i) discarded|=digits[i]!='0';
        if (keep>=0) {
            int more=0;
            for (int i=keep+1;i<(int)length;++i) more|=digits[i]!='0';
            above_half=digits[keep]>'5' || (digits[keep]=='5' && more);
            tie=digits[keep]=='5' && !more;
        }
    }
    unsigned odd=keep>0 && keep<=(int)length && ((digits[keep-1]-'0')&1);
    int round_up=mode==FE_TONEAREST?(above_half||(tie&&odd)):
                 discarded && ((mode==FE_UPWARD&&!negative)||(mode==FE_DOWNWARD&&negative));
    unsigned retained=keep>0?(unsigned)keep:0;
    unsigned count=retained>precision?retained:precision+1;
    unsigned whole=count-precision, pad=count-retained;
    for (unsigned j=0;j<count;++j) {
        if (precision && j==whole) *cursor++='.';
        *cursor++=j<pad || j-pad>=length?'0':digits[j-pad];
    }
    *cursor='\0';
    if (round_up) {
        char *first=out+negative;
        char *at=cursor;
        while (at>first) {
            --at;
            if (*at=='.') continue;
            if (*at!='9') {++*at;return 1;}
            *at='0';
        }
        memmove(first+1,first,(size_t)(cursor-first)+1);
        *first='1';
    }
    return 1;
}

static inline int pve_fixed_named(const char *key,double value)
{
    char text[PVE_FIXED_CAPACITY];
    int saved=errno;
    int adapted=!strcmp(localeconv()->decimal_point,".") && pve_fixed(text,value,6,fegetround());
    errno=saved;
    return adapted?printf("%s = %s,\n",key,text):printf("%s = %f,\n",key,value);
}

static inline int pve_fixed_item(double value)
{
    char text[PVE_FIXED_CAPACITY];
    int saved=errno;
    int adapted=!strcmp(localeconv()->decimal_point,".") && pve_fixed(text,value,6,fegetround());
    errno=saved;
    return adapted?printf("%s,\n",text):printf("%f,\n",value);
}
#endif

