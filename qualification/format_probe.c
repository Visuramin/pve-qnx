#include "fixed.h"
#include "format_cases.h"
int main(void)
{
    int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    if (!setlocale(LC_ALL,"C")) return 2;
    for (unsigned m=0;m<4;++m) {
        if (fesetround(modes[m])) return 3;
        for (unsigned i=0;i<sizeof(samples)/sizeof(*samples);++i) {
            double value;
            memcpy(&value,&samples[i].bits,sizeof value);
            unsigned p=samples[i].precision;
            char text[PVE_FIXED_CAPACITY];
            if (!pve_fixed(text,value,p,modes[m])) return 4;
            printf("%u %u %s|%.*f\n",m,i,text,(int)p,value);
        }
    }
    uint64_t bits=UINT64_C(0x44a52d02c7e14af6);
    double value;
    memcpy(&value,&bits,sizeof value);
    if (fesetround(FE_TONEAREST)) return 5;
    printf("control %.6f|%.6e|%.6g\n",value,value,value);
    return 0;
}

