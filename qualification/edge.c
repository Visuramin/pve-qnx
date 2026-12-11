#include <stdio.h>
#include <fenv.h>
#include <inttypes.h>
#include <fnmatch.h>
#include "numeric.h"
#include "exact.h"
#include "edge_inputs.h"

int main(void) {
    const char *locales[]={"C","de_DE.UTF-8","fr_FR.UTF-8","C.UTF-8"};
    for (unsigned i=0;i<4;i++) {
        const char *status=setlocale(LC_NUMERIC,locales[i]);
        printf("L %u %d %s\n",i,status!=NULL,status?localeconv()->decimal_point:"-");
        if (status && strcmp(localeconv()->decimal_point,".")) {
            char *a,*b; errno=0;double x=strtod("1,25",&a);int err=errno;
            errno=0;double y=pve_exact("1,25",&b);
            if (a!=b || err!=errno || memcmp(&x,&y,8)) return 3;
        }
    }
    if (!setlocale(LC_NUMERIC,"C")) return 3;
    int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    printf("F %d\n",FE_INVALID|FE_DIVBYZERO|FE_OVERFLOW|FE_UNDERFLOW|FE_INEXACT);
    double (*volatile funcs[])(const char*,char**)={strtod,pve_nearest,pve_exact};
    for (unsigned m=0;m<4;m++) {
        if (fesetround(modes[m])) {printf("S %u\n",m);continue;}
        for (unsigned i=0;i<sizeof inputs/sizeof *inputs;i++) for (unsigned k=0;k<3;k++) {
            char *end;feclearexcept(FE_ALL_EXCEPT);errno=EDOM;
            double v=funcs[k](inputs[i],&end);
            int err=errno,flags=fetestexcept(FE_ALL_EXCEPT);
            uint64_t w;memcpy(&w,&v,8);
            printf("E %u %u %u %016" PRIx64 " %ld %d %d\n",m,i,k,w,(long)(end-inputs[i]),err,flags);
        }
        for (unsigned i=0;i<sizeof inputs/sizeof *inputs;i++) {
            char *end;feclearexcept(FE_ALL_EXCEPT);errno=EDOM;
            double native=funcs[0](inputs[i],&end);int before_errno=errno,before=fetestexcept(FE_ALL_EXCEPT);
            double result=pve_finish_decimal(inputs[i],end,native);
            int after_errno=errno,after=fetestexcept(FE_ALL_EXCEPT);
            uint64_t w;memcpy(&w,&result,8);
            feclearexcept(FE_ALL_EXCEPT);errno=EDOM;double control=funcs[0](inputs[i],&end);
            uint64_t cw;memcpy(&cw,&control,8);
            int control_flags=fetestexcept(FE_ALL_EXCEPT);
            printf("P %u %u %d %d %d %d %016" PRIx64 " %d %016" PRIx64 "\n",m,i,before_errno,after_errno,before,after,w,control_flags,cw);
        }
    }
    struct glob {const char *pattern,*text; int flags;} g[]={
        {"*.c","a.c",0},{"a?c","ac",0},{"src/*","src/lib/a",FNM_PATHNAME},{"src/*","src/a",FNM_PATHNAME},
        {"*",".cfg",FNM_PERIOD},{".*",".cfg",FNM_PERIOD},{"[abc]","b",0},{"[!ab]","b",0},
        {"a\\*","a*",0},{"a\\*","a*",FNM_NOESCAPE},{"","",0},{"*","",0}};
    for(unsigned i=0;i<sizeof g/sizeof *g;i++)printf("G %u %d\n",i,fnmatch(g[i].pattern,g[i].text,g[i].flags)==0);
    return 0;
}
