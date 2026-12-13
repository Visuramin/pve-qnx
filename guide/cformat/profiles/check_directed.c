/* MIT. Reviewable smoke test for the optional profiles. */
#include "directed.h"
#include "directed_format.h"
#include <stdio.h>

static int check(int mode, uint64_t tie, const char *small) {
    const char *sample="1.00000000000000011102230246251565404236316680908203125x";
    if (fesetround(mode) || fegetround()!=mode) return 1;
    char *end;
    double d=pve_directed_strtod(sample,&end);
    uint64_t raw;
    memcpy(&raw,&d,sizeof raw);
    if (raw!=tie || strcmp(end,"x")) return 2;
    const char *minus="-";
    d=pve_directed_strtod(minus,&end);
    memcpy(&raw,&d,sizeof raw);
    if (raw || end!=minus) return 3;
    d=pve_directed_strtod("-0.0",NULL);
    memcpy(&raw,&d,sizeof raw);
    if (raw!=(UINT64_C(1)<<63)) return 4;
    char out[64];
    if (pve_directed_snprintf(out,sizeof out,"%.2f",-.000003)!=5 ||
        strcmp(out,small)) return 5;
    if (pve_directed_snprintf(out,sizeof out,"%.3A",1.5)!=10 ||
        strcmp(out,"0X1.800P+0")) return 6;
    if (pve_directed_snprintf(NULL,0,"%.*g",2,1.5)!=3) return 7;
    int i=1;
    if (pve_directed_snprintf(out,2,"%.*f",i++,1.5)!=3 ||
        strcmp(out,"1") || i!=2 || fegetround()!=mode) return 8;
    return 0;
}

int main(void) {
    const int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    for (unsigned i=0;i<4;i++) {
        int rc=check(modes[i],UINT64_C(0x3ff0000000000000)+(i==2),
                     i==1?"-0.01":"-0.00");
        if (rc) {
            fprintf(stderr,"Mode index %u failed check %d\n",i,rc);
            return rc;
        }
    }
    puts("Four modes passed");
    return 0;
}
