/* PVE. Only called on Lua 5.4.8's validated binary64 decimal format branch. */
#ifndef PVE_LUA_DECIMAL_FORMAT_H
#define PVE_LUA_DECIMAL_FORMAT_H
#include <errno.h>
#include <fenv.h>
#include <float.h>
#include <locale.h>
#include <stdint.h>
#include <string.h>

_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024 && FLT_RADIX==2,
               "requires binary64");

typedef struct {
    char digits[792]; /* 53-bit coefficient times 5^1074 needs at most 768 digits */
    int used, exponent; /* first digit is multiplied by 10^exponent */
} pve_dec;

/* Reconstruct the exact finite magnitude without a floating-point operation. */
static void pve_expand(pve_dec *x, uint64_t word) {
    int exp=(int)((word>>52)&2047);
    uint64_t significand=word & UINT64_C(0xfffffffffffff);
    if (exp) significand |= UINT64_C(1)<<52;
    int shift=significand ? (exp ? exp-1075 : -1074) : 0;
    uint32_t limbs[88]={(uint32_t)(significand%1000000000),(uint32_t)(significand/1000000000)};
    int size=limbs[1]?2:1;
    for (int n=shift<0?-shift:shift; n;) {
        int max_chunk=shift<0?12:29;
        int chunk=n>max_chunk?max_chunk:n;
        uint32_t multiplier=1;
        for (int j=0;j<chunk;j++) multiplier*=shift<0?5:2;
        uint64_t carry=0;
        for (int j=0;j<size;j++) {
            uint64_t p=(uint64_t)limbs[j]*multiplier+carry;
            limbs[j]=(uint32_t)(p%1000000000);
            carry=p/1000000000;
        }
        if (carry) limbs[size++]=(uint32_t)carry;
        n-=chunk;
    }
    x->used=0;
    while (size) {
        uint32_t part=limbs[--size];
        for (uint32_t power=100000000;power;power/=10) {
            unsigned d=part/power;
            if (d || x->used || power==1) x->digits[x->used++]=(char)('0'+d);
            part%=power;
        }
    }
    x->exponent=x->used-1+(shift<0?shift:0);
}

/* Round once, nearest with ties to even. A carry can change the %g style. */
static void pve_round_sig(pve_dec *x,int count) {
    if (count>=x->used) return;
    int up=0;
    if (count>=0) {
        char first=x->digits[count];
        up=first>'5';
        if (first=='5') {
            up=count>0 && ((x->digits[count-1]-'0')&1);
            for (int j=count+1;j<x->used;j++) up|=x->digits[j]!='0';
        }
    }
    if (up) {
        while (count && x->digits[count-1]=='9') count--;
        if (count) x->digits[count-1]++;
        else {
            x->digits[0]='1';
            x->exponent++;
            count=1;
        }
    } else if (count<=0) {
        x->digits[0]='0';
        x->exponent=0;
        count=1;
    }
    x->used=count;
}

static char pve_sig(const pve_dec *x,int pos) {
    return pos>=0 && pos<x->used ? x->digits[pos] : '0';
}

/* Lua allows two digits each for field width and precision. An empty
   precision after '.' denotes zero. Format validity stays under Lua's control. */
static int pve_two_digits(const char **s) {
    int n=0;
    for (int i=0;i<2 && **s>='0' && **s<='9';i++) n=10*n+*(*s)++-'0';
    return n;
}

static int pve_format_try(char *out,size_t capacity,const char *form,double value,
                          int mode,const char *radix) {
    if (mode!=FE_TONEAREST || !radix || strcmp(radix,".") || *form++!='%') return -1;
    int plus=0,space=0,left=0,zero=0,alt=0;
    while (*form && strchr("+- 0#",*form)) {
        plus|=*form=='+';
        left|=*form=='-';
        space|=*form==' ';
        zero|=*form=='0';
        alt|=*form=='#';
        form++;
    }
    int width=pve_two_digits(&form), precision=6;
    if (*form=='.') {
        form++;
        precision=pve_two_digits(&form);
    }
    char family=*form;
    if (!family || !strchr("feEgG",family) || form[1]) return -1;
    uint64_t word;
    memcpy(&word,&value,sizeof word);
    if (((word>>52)&2047)==2047) return -1;
    char sign=(word>>63)?'-':plus?'+':space?' ':0;
    pve_dec x;
    pve_expand(&x,word);
    int general=family=='g'||family=='G';
    int scientific=family=='e'||family=='E';
    if (general && !precision) precision=1;
    pve_round_sig(&x,general ? precision : precision+1+(scientific?0:x.exponent));
    if (general) {
        scientific=x.exponent < -4 || x.exponent >= precision;
        precision-=scientific?1:x.exponent+1;
    }

    /* Max fixed length 309 + 1 + 99. Scientific and general fit in 108. */
    char number[410];
    int n=0,point=scientific?0:x.exponent;
    for (int i=0;i<=point;i++) number[n++]=pve_sig(&x,i);
    if (point<0) number[n++]='0';
    if (precision || alt) number[n++]='.';
    for (int i=1;i<=precision;i++) number[n++]=pve_sig(&x,point+i);
    if (general && !alt && precision) {
        while (number[n-1]=='0') n--;
        if (number[n-1]=='.') n--;
    }
    if (scientific) {
        int power=x.exponent;
        number[n++]=(family=='E'||family=='G')?'E':'e';
        number[n++]=power<0?'-':'+';
        if (power<0) power=-power;
        if (power>=100) number[n++]=(char)('0'+power/100);
        number[n++]=(char)('0'+power/10%10);
        number[n++]=(char)('0'+power%10);
    }
    int length=n+(sign!=0);
    int pad=width>length ? width-length : 0;
    if ((size_t)(length+pad)>=capacity) return -1;
    char *p=out;
    if (!left && !zero) { memset(p,' ',(size_t)pad); p+=pad; }
    if (sign) *p++=sign;
    if (!left && zero) { memset(p,'0',(size_t)pad); p+=pad; }
    memcpy(p,number,(size_t)n);
    p+=n;
    if (left) { memset(p,' ',(size_t)pad); p+=pad; }
    *p='\0';
    return length+pad;
}

/* A negative result leaves out untouched for Lua's existing l_sprintf.
   This is an internal item formatter, not a replacement for snprintf. */
static int pve_format_decimal(char *out,size_t capacity,const char *form,double value) {
    int saved=errno;
    int n=pve_format_try(out,capacity,form,value,fegetround(),localeconv()->decimal_point);
    errno=saved;
    return n;
}
#endif
