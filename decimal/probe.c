#include <inttypes.h>
#include <stdio.h>
#include "numeric.h"
#include "samples.h"
int main(void)
{
    for (unsigned i=0;i<COUNT;++i) {
        for (int mode=0;mode<3;++mode) {
            char *end; errno=0;
            double v=mode==0?strtod(samples[i].text,&end):mode==1?pve_wide(samples[i].text,&end):pve_nearest(samples[i].text,&end);
            int error=errno;
            uint64_t b;memcpy(&b,&v,8);
            printf("%u %d %016" PRIx64 " %ld %d\n",i,mode,b,(long)(end-samples[i].text),error);
        }
    }
    return fflush(stdout)!=0;
}
