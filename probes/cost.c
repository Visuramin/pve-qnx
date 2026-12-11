#include <inttypes.h>
#include <stdio.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include "generated.h"
#include "manual.h"

int main(void)
{
    const uint64_t frequency=SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    const char *inputs[]={"2024-02-29","2000-03-01","2015-03-05","2031-06-30"};
    volatile unsigned sink=0;
    if (!frequency) return 2;
    for (int batch=-1;batch<9;++batch) {
        for (int j=0;j<3;++j) {
            int mode=(j+batch+3)%3;
            uint64_t begin=ClockCycles();
            for (int i=0;i<20000;++i) {
                struct tm d={0};
                const char *s=inputs[i%4];
                char *e=mode==0?strptime(s,"%Y-%m-%d",&d):
                        mode==1?pve_parse_1(s,"%Y-%m-%d",&d):manual_parse(s,"%Y-%m-%d",&d);
                sink+=(e!=NULL)+d.tm_wday;
            }
            uint64_t delta=ClockCycles()-begin;
            if (batch>=0) printf("%d %d 20000 %" PRIu64 " %" PRIu64 "\n",batch,mode,delta,frequency);
        }
    }
    return sink==0;
}
