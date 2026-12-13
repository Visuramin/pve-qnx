/* MIT. A local QNX diagnostic consumer for the two documented sample schemas.
 * It receives two independent streams and compares each frame with a snapshot.
 * Only use these fixed-schema fixtures. This is not a general JSON decoder. */
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <time.h>
#include <math.h>
#include "exact.h"

enum { CAP=128, WORDS=5 };
struct frame { uint32_t source,id; uint64_t values[WORDS]; };
static uint64_t reference[CAP][WORDS];
static int deadline(int flags) {
    uint64_t t=4000000000ULL;
    return TimerTimeout(CLOCK_MONOTONIC,flags,NULL,&t,NULL);
}
static int send_frame(int co, void *p, int size, int err) {
    unsigned reply=3;
    if (deadline(_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY)<0) return 1;
    int rc=MsgSend(co,p,size,&reply,sizeof reply);
    return err ? !(rc==-1 && errno==err) : !(rc==0 && reply<=1);
}
static int produce(int owner,int ch,int sender,int n) {
    int co=ConnectAttach(ND_LOCAL_NODE,owner,ch,_NTO_SIDE_CHANNEL,0);
    if (co<0) return 2;
    FILE *f=fopen(sender ? "restored" : "original","r");
    if (!f) return 3;
    struct frame x={0};
    x.source=sender;
    for (int row=0;row<n;row++) {
        char line[8192];
        if (!fgets(line,sizeof line,f)) return 4;
        x.id=(uint32_t)row;
        int used=0;
        for (char *p=line; *p;) {
            if (*p!='-' && (*p<'0' || *p>'9')) {p++;continue;}
            char *end;
            double value=pve_exact(p,&end);
            if (end==p) return 5;
            if (memchr(p,'.',end-p) || memchr(p,'e',end-p) || memchr(p,'E',end-p)) {
                if (used>=WORDS || !isfinite(value)) return 6;
                memcpy(&x.values[used++],&value,8);
            }
            p=end;
        }
        if (used!=WORDS || send_frame(co,&x,sizeof x,0)) return 7;
        if (!row) {
            struct { struct frame data; int extra; } long_frame={x,1};
            if (send_frame(co,&x,4,EINVAL) || send_frame(co,&long_frame,sizeof long_frame,EINVAL)
                || send_frame(co,&x,sizeof x,EALREADY)) return 8;
            x.id=(uint32_t)n;
            if (send_frame(co,&x,sizeof x,ERANGE)) return 9;
            x.id=1;
            x.values[0]=UINT64_C(0x7ff8000000000000);
            if (send_frame(co,&x,sizeof x,EDOM)) return 10;
        }
    }
    if (fgetc(f)!=EOF || ferror(f) || fclose(f) || ConnectDetach(co)<0) return 11;
    return 0;
}
int main(void) {
    FILE *f=fopen("expected","r");
    if (!f) return 12;
    int n;
    if (fscanf(f,"%d",&n)!=1 || n<2 || n>CAP) return 13;
    for (int i=0;i<n;i++) for(int j=0;j<WORDS;j++)
        if(fscanf(f,"%" SCNx64,&reference[i][j])!=1) return 14;
    fclose(f);
    int owner=getpid(), ch=ChannelCreate(0);
    if (ch<0) return 15;
    pid_t pid[2];
    for (int s=0;s<2;s++) {
        pid[s]=fork();
        if (pid[s]<0) return 16;
        if (!pid[s]) _exit(produce(owner,ch,s,n));
    }
    printf("PIDS %d %d %d\n",owner,(int)pid[0],(int)pid[1]);
    unsigned next[2]={0,0}, fails[2]={0,0};
    for (int step=0;step<2*(n+5);step++) {
        struct frame x={0};
        struct _msg_info info;
        if(deadline(_NTO_TIMEOUT_RECEIVE)<0) return 17;
        int id=MsgReceive(ch,&x,sizeof x,&info);
        if (id<=0) return 18;
        int err=0;
        if(info.msglen!=sizeof x || info.srcmsglen!=sizeof x) err=EINVAL;
        else if(x.source>=2 || info.pid!=pid[x.source] || x.id>=(unsigned)n) err=ERANGE;
        else if(x.id!=next[x.source]) err=EALREADY;
        else for(int i=0;i<WORDS;i++)
            if(((x.values[i]>>52)&2047)==2047) err=EDOM;
        if(err){
            printf("CONTROL %d %d %d\n",info.pid,(int)info.srcmsglen,err);
            if(MsgError(id,err)<0) return 19;
            continue;
        }
        unsigned changed=memcmp(x.values,reference[x.id],sizeof x.values)!=0;
        fails[x.source]+=changed;
        next[x.source]++;
        printf("FRAME %u %u %u",x.source,x.id,changed);
        for (int j=0;j<WORDS;j++) printf(" %016" PRIx64,x.values[j]);
        puts("");
        if(MsgReply(id,0,&changed,sizeof changed)<0) return 20;
    }
    for(int s=0;s<2;s++) {
        int status;
        if(waitpid(pid[s],&status,0)!=pid[s] || !WIFEXITED(status) || WEXITSTATUS(status)
           || next[s]!=(unsigned)n) return 21;
    }
    uint64_t ns=20000000;
    struct frame idle={0};
    if (TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,NULL,&ns,NULL)<0 ||
        MsgReceive(ch,&idle,sizeof idle,NULL)!=-1 || errno!=ETIMEDOUT) return 22;
    int tmp=ConnectAttach(ND_LOCAL_NODE,owner,ch,_NTO_SIDE_CHANNEL,0);
    if(tmp<0 || ChannelDestroy(ch)<0 || deadline(_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY)<0 ||
       MsgSend(tmp,&idle,sizeof idle,NULL,0)!=-1) return 23;
    printf("CLOSED %d\n",errno);
    printf("COMPLETE %u %u %u %u TIMEOUT\n",next[0],next[1],fails[0],fails[1]);
    return 0;
}
