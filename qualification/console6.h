/* MIT, PVE. Literal %f or %g, six digits, FE_TONEAREST, finite binary64.
 * This component serves a terminal transcript. It does not promise to
 * reproduce the exception flags of a native printf conversion. */
#ifndef PVE_CONSOLE6_H
#define PVE_CONSOLE6_H
#include <errno.h>
#include <fenv.h>
#include <inttypes.h>
#include <locale.h>
#include <float.h>
#include <stdio.h>
#include <string.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 &&
               FLT_RADIX==2, "binary64 only");
#ifdef PVE_GENERAL
#include "lua_decimal_format.h"
#endif
#ifdef PVE_COMPACT
/* Convert binary64 to a decimal integer times 10^-scale. Digits are
 * little-endian. At most 768 digits before rounding, plus one carry.
 * For fixed format, eliminate the powers of two in 10^6 up front.
 * For general format round once to six significant digits before
 * selecting the decimal point position or the exponent. */
static int pve_six(char *dst, uint64_t w, int general) {
    unsigned e = (unsigned)(w >> 52) & 2047;
    uint64_t m = w & UINT64_C(0xfffffffffffff);
    if (e == 2047) return 0;
    if (w >> 63) *dst++ = '-';
    if (e) m |= UINT64_C(1)<<52;
    if (!m) {
        strcpy(dst, general ? "0" : "0.000000");
        return 1;
    }
    int shift = e ? (int)e - 1075 : -1074;
    if (!general) shift += 6;
    int scale = shift < 0 ? -shift : 0;
    unsigned char d[800];
    int n = 0;
    while (m) { d[n++] = m%10; m /= 10; }
    int twos = shift > 0 ? shift : 0;
    int fives = scale + (general ? 0 : 6);
    while (twos || fives) {
        unsigned factor = 1, carry = 0;
        while (twos && factor <= 10000000u) { factor *= 2; --twos; }
        while (fives && factor <= 10000000u) { factor *= 5; --fives; }
        for (int i=0; i<n; ++i) {
            unsigned t = factor*d[i] + carry;
            d[i] = t%10; carry = t/10;
        }
        while (carry) { d[n++] = carry%10; carry /= 10; }
    }
    int cut = general ? (n>6 ? n-6 : 0) : scale;
    if (cut && cut<=n) {
        int more=0;
        for (int i=0; i<cut-1; ++i) more |= d[i];
        if (d[cut-1]>5 || (d[cut-1]==5 && (more || (cut<n && (d[cut]&1))))) {
            int i=cut;
            while (i<n && d[i]==9) d[i++]=0;
            if (i==n) d[n++]=1; else ++d[i];
        }
    }
    if (!general) {
        for (int i=(n-cut>7 ? n-cut : 7)-1; i>=0; --i) {
            if (i==5) *dst++='.';
            *dst++=i+cut<n ? '0'+d[i+cut] : '0';
        }
    } else {
        int exponent = n-scale-1;
        int scientific = exponent < -4 || exponent >= 6;
        int point = scientific ? 0 : exponent;
        while (cut<n-1 && !d[cut]) ++cut;
        int last = point-(n-1-cut);
        for (int i=point>0 ? point : 0; i>=(last<0 ? last : 0); --i) {
            int j=n-1-point+i;
            if (i==-1) *dst++='.';
            *dst++=j>=cut && j<n ? '0'+d[j] : '0';
        }
        if (scientific) {
            *dst++='e'; *dst++=exponent<0 ? '-' : '+';
            if (exponent<0) exponent=-exponent;
            if (exponent>=100) *dst++='0'+exponent/100;
            *dst++='0'+exponent/10%10;
            *dst++='0'+exponent%10;
        }
    }
    *dst=0;
    return 1;
}
#endif
static int pve_line6(const char *format,double value,int method) {
    int saved=errno, ok=0;
    const char *pct=strchr(format,'%');
    char text[412];
    uint64_t word;
    memcpy(&word,&value,sizeof word);
#ifdef PVE_TRACE6
    fenv_t env;
    if (fegetenv(&env)) return -1;
    fprintf(stderr,"@pve6 %016" PRIx64 "\n",word);
    if (fesetenv(&env)) return -1;
#endif
    if (pct && pct-format<=64 && (!strcmp(pct,"%f\n") || !strcmp(pct,"%g\n")) &&
        ((word>>52)&2047)!=2047 && fegetround()==FE_TONEAREST &&
        !strcmp(localeconv()->decimal_point,".")) {
#ifdef PVE_GENERAL
        if (method==1) ok=pve_format_decimal(text,sizeof text,pct[1]=='g'?"%g":"%f",value)>=0;
#endif
#ifdef PVE_COMPACT
        if (method==2) ok=pve_six(text,word,pct[1]=='g');
#endif
    }
    errno=saved;
    return ok ? printf("%.*s%s\n",(int)(pct-format),format,text) : printf(format,value);
}
static inline int pve_line0(const char *fmt,double arg) { return pve_line6(fmt,arg,0); }
static inline int pve_line1(const char *fmt,double arg) { return pve_line6(fmt,arg,1); }
static inline int pve_line2(const char *fmt,double arg) { return pve_line6(fmt,arg,2); }
#endif
