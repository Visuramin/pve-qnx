#include <stdio.h>
#include <math.h>
#include "numeric.h"

int main(void)
{
    const char *cases[]={"nan","inf","-inf","0x1.ap0"," 1.25","-0","1e-250","1e250",
                         "2.0e999","1.25,tail","plain","9.25"};
    for (unsigned i=0;i<sizeof cases/sizeof *cases;++i) {
        if (i==11 && fesetround(FE_DOWNWARD)) return 3;
        char *a,*b;
        errno=EDOM;double v=strtod(cases[i],&a);int e1=errno;
        errno=EDOM;double w=pve_nearest(cases[i],&b);int e2=errno;
        if (a!=b || e1!=e2 || memcmp(&v,&w,sizeof v)) {printf("guard %u failed\n",i);return 1;}
    }
    puts("fallback and contract checks 12/12");return 0;
}
