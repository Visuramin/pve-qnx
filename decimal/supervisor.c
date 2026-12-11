/* A local QNX coordinator checks messages from a separate, newly executed candidate. */
#include <errno.h>
#include <inttypes.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "wire.h"
#include "samples.h"

int main(int argc,char **argv)
{
    const char *allowed[]={"./cnative","./ccand","./cwide","./pnative","./pcand","./pwide"};
    if (argc!=3) return 2;
    unsigned batch=(unsigned)atoi(argv[2]);
    if (batch!=1 && batch!=PVE_BATCH) return 2;
    unsigned i;
    for (i=0;i<sizeof allowed/sizeof *allowed;++i) if (!strcmp(argv[1],allowed[i])) break;
    if (i==sizeof allowed/sizeof *allowed) return 2;
    int chid=ChannelCreate(0);
    if (chid<0) {perror("ChannelCreate");return 2;}
    char ch[24];snprintf(ch,sizeof ch,"%d",chid);
    pid_t child=fork();
    if (child<0) return 2;
    if (child==0) {
        execl(allowed[i],allowed[i],"ipc",ch,argv[2],(char *)NULL);
        _exit(3);
    }
    unsigned rows=0,mismatch=0,messages=0;
    struct pve_value received[COUNT];
    uint64_t wire=0,start=ClockCycles();
    while (rows<COUNT) {
        struct pve_frame f;
        struct _msg_info info;
        uint64_t timeout=UINT64_C(4000000000);
        if (TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,NULL,&timeout,NULL)==-1) break;
        int rcvid=MsgReceive(chid,&f,sizeof f,&info);
        if (rcvid==-1) {perror("MsgReceive");break;}
        if (rcvid==0) continue;
        size_t bytes=offsetof(struct pve_frame,values)+f.count*sizeof(f.values[0]);
        if (info.pid!=child || f.start!=rows || f.count==0 || f.count>batch ||
            f.count>COUNT-rows || info.msglen!=(int)bytes || info.srcmsglen!=(int)bytes) {
            MsgError(rcvid,EINVAL);break;
        }
        for (unsigned j=0;j<f.count;++j) {
            received[rows+j]=f.values[j];
            mismatch+=f.values[j].valid!=1 || f.values[j].bits!=samples[rows+j].bits;
        }
        rows+=f.count;wire+=bytes;++messages;
        if (MsgReply(rcvid,0,NULL,0)==-1) break;
    }
    if (rows!=COUNT) kill(child,SIGKILL);
    int status=0;
    if (waitpid(child,&status,0)!=child) return 2;
    uint64_t elapsed=ClockCycles()-start;
    ChannelDestroy(chid);
    if (rows!=COUNT || !WIFEXITED(status) || WEXITSTATUS(status)!=0) return 2;
    for (unsigned j=0;j<COUNT;++j)
        printf("%u %u %016" PRIx64 "\n",j,received[j].valid,received[j].bits);
    printf("rows=%u mismatch=%u messages=%u payload_bytes=%" PRIu64 " ticks=%" PRIu64 " hz=%" PRIu64 "\n",
           rows,mismatch,messages,wire,elapsed,(uint64_t)SYSPAGE_ENTRY(qtime)->cycles_per_sec);
    return 0;
}
