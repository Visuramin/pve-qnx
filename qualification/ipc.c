/* Fixed-size local echo experiment. Timing begins before the first send after attach. */
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/syspage.h>
#include <sys/wait.h>
#include <time.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <errno.h>
enum { ROWS=390, ROUNDS=11 };
struct frame { uint32_t first,count; uint64_t data[16]; };
static uint64_t cpu_ns(void) {
    struct timespec ts;
    if(clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&ts))return 0;
    return (uint64_t)ts.tv_sec*1000000000u+ts.tv_nsec;
}
static int trial(unsigned batch,unsigned rep) {
    int ch=ChannelCreate(0);
    if(ch<0)return 2;
    pid_t parent=getpid(),child=fork();
    if(child<0)return 2;
    if(!child){
        int co=ConnectAttach(ND_LOCAL_NODE,parent,ch,_NTO_SIDE_CHANNEL,0);
        if(co<0)_exit(2);
        uint64_t times[ROWS],tag=0,usage=cpu_ns(),t0=ClockCycles();
        unsigned count=0;
        for(unsigned i=0;i<ROWS;i+=batch){
            struct frame msg={0}; msg.first=i;msg.count=ROWS-i<batch?ROWS-i:batch;
            uint64_t wanted=0;
            for(unsigned j=0;j<msg.count;j++){msg.data[j]=1+i+j;wanted+=msg.data[j];}
            uint64_t timeout=UINT64_C(4000000000);
            if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,NULL,&timeout,NULL)<0)_exit(4);
            uint64_t start=ClockCycles();
            if(MsgSend(co,&msg,8+8*msg.count,&tag,sizeof tag)<0 || tag!=wanted)_exit(3);
            times[count++]=ClockCycles()-start;
        }
        uint64_t elapsed=ClockCycles()-t0,used=cpu_ns()-usage;
        printf("R %u %u %u %" PRIu64 " %" PRIu64,rep,batch,count,elapsed,used);
        for(unsigned i=0;i<count;i++)printf(" %" PRIu64,times[i]);
        putchar('\n');fflush(stdout);ConnectDetach(co);_exit(0);
    }
    unsigned received=0;
    while(received<ROWS){
        struct frame m;struct _msg_info info;
        uint64_t timeout=UINT64_C(4000000000);
        if(TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,NULL,&timeout,NULL)<0)break;
        int rid=MsgReceive(ch,&m,sizeof m,&info);
        if(rid<0)break;
        if(!rid)continue;
        if(info.pid!=child||m.first!=received||m.count>batch||!m.count||m.count>ROWS-received||
           info.msglen!=(int)(8+8*m.count)||info.srcmsglen!=info.msglen){MsgError(rid,EINVAL);break;}
        uint64_t sum=0; int valid=1;
        for(unsigned j=0;j<m.count;j++){
            if(m.data[j]!=received+j+1){valid=0;break;}
            sum+=m.data[j];
        }
        if(!valid){MsgError(rid,EINVAL);break;}
        if(MsgReply(rid,0,&sum,sizeof sum)<0)break;
        received+=m.count;
    }
    ChannelDestroy(ch);
    int status=0;waitpid(child,&status,0);
    return received==ROWS && WIFEXITED(status) && WEXITSTATUS(status)==0?0:3;
}
int main(void) {
    printf("H %" PRIu64 "\n",(uint64_t)SYSPAGE_ENTRY(qtime)->cycles_per_sec);fflush(stdout);
    for(unsigned i=0;i<ROUNDS;i++){
        if(trial(i%2?16:1,i)||trial(i%2?1:16,i))return 2;
    }
    /* An empty local channel must time out. */
    int ch=ChannelCreate(0);char buf[32];uint64_t ns=UINT64_C(20000000),start=ClockCycles();
    if(ch<0||TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,NULL,&ns,NULL)<0)return 3;
    int rc=MsgReceive(ch,buf,sizeof buf,NULL),timed=(rc<0&&errno==ETIMEDOUT);
    printf("T %d %" PRIu64 "\n",timed,(uint64_t)(ClockCycles()-start));ChannelDestroy(ch);
    return timed?0:3;
}
