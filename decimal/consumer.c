/* Exercise the genuine public JSON API. The candidate library never receives an oracle. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "samples.h"
#include "wire.h"
#ifdef USE_CJSON
#include "cJSON.h"
#else
#include "parson.h"
#endif
#ifdef __QNXNTO__
#include <stddef.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/syspage.h>
#endif

static struct pve_value parse(const char *token)
{
    struct pve_value result={0};
    char doc[192];
    int n=snprintf(doc,sizeof doc,"{\"value\":%s,\"unit\":\"sample\"}",token);
    if (n<0 || (size_t)n>=sizeof doc) return result;
    double number=0;
#ifdef USE_CJSON
    const char *end=NULL;
    cJSON *obj=cJSON_ParseWithOpts(doc,&end,1);
    const cJSON *value=cJSON_GetObjectItemCaseSensitive(obj,"value");
    const cJSON *unit=cJSON_GetObjectItemCaseSensitive(obj,"unit");
    if (cJSON_IsNumber(value) && cJSON_IsString(unit) && !strcmp(unit->valuestring,"sample") && end && *end=='\0') {
        number=cJSON_GetNumberValue(value);result.valid=1;
    }
    cJSON_Delete(obj);
#else
    JSON_Value *tree=json_parse_string(doc);
    const JSON_Object *obj=json_value_get_object(tree);
    const JSON_Value *value=json_object_get_value(obj,"value");
    const char *unit=json_object_get_string(obj,"unit");
    if (json_value_get_type(value)==JSONNumber && unit && !strcmp(unit,"sample")) {
        number=json_value_get_number(value);result.valid=1;
    }
    json_value_free(tree);
#endif
    memcpy(&result.bits,&number,sizeof number);
    return result;
}

#ifdef __QNXNTO__
static int send_results(int chid,unsigned batch)
{
    if (batch!=1 && batch!=PVE_BATCH) return 2;
    int coid=ConnectAttach(ND_LOCAL_NODE,getppid(),chid,_NTO_SIDE_CHANNEL,0);
    if (coid==-1) {perror("ConnectAttach");return 2;}
    for (unsigned start=0;start<COUNT;start+=batch) {
        struct pve_frame frame={0};
        frame.start=start;frame.count=(COUNT-start<batch)?COUNT-start:batch;
        for (unsigned j=0;j<frame.count;++j) frame.values[j]=parse(samples[start+j].text);
        size_t bytes=offsetof(struct pve_frame,values)+frame.count*sizeof(frame.values[0]);
        if (MsgSend(coid,&frame,bytes,NULL,0)==-1) {perror("MsgSend");return 2;}
    }
    return ConnectDetach(coid)==-1;
}

static int benchmark(void)
{
    volatile uint64_t sink=0;
    uint64_t freq=SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    for (int batch=-1;batch<7;++batch) {
        uint64_t start=ClockCycles();
        for (int repeat=0;repeat<8;++repeat) for (unsigned i=0;i<COUNT;++i) sink^=parse(samples[i].text).bits;
        uint64_t ticks=ClockCycles()-start;
        if (batch>=0) printf("%d %u %" PRIu64 " %" PRIu64 "\n",batch,8*COUNT,ticks,freq);
    }
    (void)sink;return 0;
}
#endif
int main(int argc,char **argv)
{
    extern int read_catalog(void);
    if (argc==2 && !strcmp(argv[1],"catalog")) return read_catalog();
#ifdef __QNXNTO__
    if (argc==4 && !strcmp(argv[1],"ipc")) return send_results(atoi(argv[2]),(unsigned)atoi(argv[3]));
    if (argc==2 && !strcmp(argv[1],"bench")) return benchmark();
#endif
    if (argc!=1) return 2;
    for (unsigned i=0;i<COUNT;++i) {
        struct pve_value r=parse(samples[i].text);
        printf("%u %u %016" PRIx64 "\n",i,r.valid,r.bits);
    }
    return fflush(stdout)!=0;
}
