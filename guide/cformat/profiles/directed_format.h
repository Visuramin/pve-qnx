/* MIT. Optional finite binary64, one C-format conversion, C locale only.
   Precision, width <=99; native error/exception effects up to capacity 1024.
   Requires cformat.h and lua_decimal_format.h. No repeated caller I/O. */
#ifndef PVE_DIRECTED_FORMAT_H
#define PVE_DIRECTED_FORMAT_H
#include "cformat.h"

static inline void pve_d_round(pve_dec *x,int count,int mode,int away) {
    if (mode==FE_TONEAREST) { pve_round_sig(x,count); return; }
    if (count>=x->used) return;
    int increment=0;
    if (away)
        for (int j=count>0?count:0;j<x->used;j++) increment|=x->digits[j]!='0';
    if (count<=0) {
        x->digits[0]=increment?'1':'0';
        x->exponent=increment?x->exponent+1-count:0;
        x->used=1;
        return;
    }
    if (increment) {
        while (count && x->digits[count-1]=='9') --count;
        if (count) ++x->digits[count-1];
        else { x->digits[0]='1'; ++x->exponent; count=1; }
    }
    x->used=count;
}

static inline int pve_d_exponent(char *dst,int e,int minimum) {
    char digits[5]; int count=0;
    dst[0]=e<0?'-':'+';
    if (e<0) e=-e;
    do { digits[count++]=(char)('0'+e%10); e/=10; } while (e||count<minimum);
    for (int i=0;i<count;i++) dst[i+1]=digits[count-i-1];
    return count+1;
}

/* C hexadecimal shape: leading 1 for normal values, 0 at -1022
   for subnormals and 0 at +0 for zero. A rounded 2 keeps its exponent. */
static inline int pve_d_hex(char *dst,uint64_t word,int precision,int alt,
                            int upper,int mode,int away) {
    const char *hex=upper?"0123456789ABCDEF":"0123456789abcdef";
    int exp=(int)((word>>52)&2047);
    uint64_t sig=word&UINT64_C(0xfffffffffffff);
    if (exp) sig|=UINT64_C(1)<<52;
    int e=exp?exp-1023:sig?-1022:0;
    if (precision<0) {
        precision=13;
        while (precision && !(sig & (UINT64_C(15)<<(4*(13-precision))))) --precision;
    } else if (precision<13) {
        int shift=52-4*precision;
        uint64_t unit=UINT64_C(1)<<shift, r=sig&(unit-1);
        sig-=r;
        if ((mode==FE_TONEAREST && (r>unit/2 || (r==unit/2 && (sig&unit))))
            || (away && r)) sig+=unit;
    }
    int n=0;
    dst[n++]=hex[sig>>52];
    if (precision||alt) dst[n++]='.';
    for (int i=1;i<=precision;i++) dst[n++]=i>13?'0':hex[(sig>>(52-4*i))&15];
    dst[n++]=upper?'P':'p';
    return n+pve_d_exponent(dst+n,e,1);
}

static inline int pve_d_decimal(char *dst,uint64_t word,int precision,int alt,
                                char family,int mode,int away) {
    pve_dec x;
    pve_expand(&x,word);
    int general=family=='g'||family=='G', scientific=family=='e'||family=='E';
    if (precision<0) precision=6;
    if (general && !precision) precision=1;
    pve_d_round(&x,general?precision:precision+1+(scientific?0:x.exponent),mode,away);
    if (general) {
        scientific=x.exponent < -4 || x.exponent>=precision;
        precision-=scientific?1:x.exponent+1;
    }
    int n=0, point=scientific?0:x.exponent;
    for (int i=0;i<=point;i++) dst[n++]=pve_sig(&x,i);
    if (point<0) dst[n++]='0';
    if (precision||alt) dst[n++]='.';
    for (int i=1;i<=precision;i++) dst[n++]=pve_sig(&x,point+i);
    if (general && !alt && precision) {
        while (dst[n-1]=='0') --n;
        if (dst[n-1]=='.') --n;
    }
    if (scientific) {
        dst[n++]=(family=='E'||family=='G')?'E':'e';
        n+=pve_d_exponent(dst+n,x.exponent,2);
    }
    return n;
}

/* Examine a copy only after the whole format has been classified. */
static inline int pve_d_render(char *out,const char *s,va_list args) {
    if (*s++!='%') return -1;
    int left=0,plus=0,space=0,zero=0,alt=0;
    while (*s && strchr("+- 0#",*s)) {
        plus|=*s=='+'; space|=*s==' '; zero|=*s=='0'; left|=*s=='-'; alt|=*s=='#'; ++s;
    }
    int wstar=*s=='*', pstar=0, width=0, precision=-1;
    if (wstar) ++s;
    else if ((width=pve_c_digits(&s))<0) return -1;
    if (*s=='.') {
        pstar=*++s=='*';
        if (pstar) ++s;
        else if ((precision=pve_c_digits(&s))<0) return -1;
    }
    char family=*s;
    if (!family || s[1] || !strchr("fFeEgGaA",family)) return -1;
    if (wstar) width=va_arg(args,int);
    if (pstar) precision=va_arg(args,int);
    if (width< -99 || width>99 || precision>99) return -1;
    if (width<0) { left=1; width=-width; }
    double value=va_arg(args,double);
    uint64_t word;
    memcpy(&word,&value,sizeof word);
    if (((word>>52)&2047)==2047 || strcmp(localeconv()->decimal_point,".")) return -1;
    int mode=fegetround();
    if (mode!=FE_TONEAREST && mode!=FE_DOWNWARD &&
        mode!=FE_UPWARD && mode!=FE_TOWARDZERO) return -1;
    int away=word>>63 ? mode==FE_DOWNWARD : mode==FE_UPWARD;
    int hex=family=='a'||family=='A';
    char number[PVE_C_BYTES], sign=word>>63?'-':plus?'+':space?' ':0;
    int n=hex ? pve_d_hex(number,word,precision,alt,family=='A',mode,away)
              : pve_d_decimal(number,word,precision,alt,family,mode,away);
    int len=n+(sign!=0)+2*hex;
    int pad=width>len ? width-len : 0;
    char *p=out;
    if (!left && !zero) { memset(p,' ',(size_t)pad); p+=pad; }
    if (sign) *p++=sign;
    if (hex) { *p++='0'; *p++=family=='A'?'X':'x'; }
    if (!left && zero) { memset(p,'0',(size_t)pad); p+=pad; }
    memcpy(p,number,(size_t)n); p+=n;
    if (left) { memset(p,' ',(size_t)pad); p+=pad; }
    *p=0;
    return len+pad;
}

static inline int pve_directed_snprintf(char *out,size_t cap,const char *form,...) {
    va_list args;
    va_start(args,form);
    int saved=errno, n=-1;
    char exact[PVE_C_BYTES], scratch[1024];
    if (cap<=sizeof scratch) {
        va_list copy;
        va_copy(copy,args);
        n=pve_d_render(exact,form,copy);
        va_end(copy);
    }
    errno=saved;
    if (n<0) n=vsnprintf(out,cap,form,args);
    else {
        int native=vsnprintf(out?scratch:NULL,cap,form,args);
        saved=errno;
        if (native<0) n=native;
        else if (cap) {
            size_t bytes=(size_t)n<cap?(size_t)n:cap-1;
            memcpy(out,exact,bytes);
            out[bytes]=0;
        }
        errno=saved;
    }
    va_end(args);
    return n;
}
#endif
