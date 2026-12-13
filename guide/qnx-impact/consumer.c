/* MIT. PVE diagnostic consumer for arrays of five finite JSON reals only.
   The host verifies the full JSON structure and each received word separately. */
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/wait.h>
#include <unistd.h>
#include <inttypes.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <time.h>
#include <math.h>
#include "exact.h"

enum { CAP=128, FIELDS=5, CONTROL=6 };
struct frame { uint32_t source, id; uint64_t values[FIELDS]; };
static uint64_t previous[CAP][FIELDS];
static int deadline(int flags) {
    uint64_t ns=4000000000ULL;
    return TimerTimeout(CLOCK_MONOTONIC,flags,NULL,&ns,NULL);
}
static int transmit(int co, const void *data, int size, int expected) {
    unsigned result=3;
    if (deadline(_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY)<0) return 1;
    int rc=MsgSend(co,data,size,&result,sizeof result);
    return expected ? !(rc==-1 && errno==expected) : !(rc==0 && result<=1);
}
static int decode(struct frame *x, char *s) {
    if (*s++!='[') return 1;
    for (int k=0;k<FIELDS;k++) {
        char *e;
        double z=pve_exact(s,&e);
        if (e==s || !isfinite(z) || *e!=(k+1==FIELDS?']':',')) return 1;
        memcpy(x->values+k,&z,8);
        s=e+1;
    }
    return strcmp(s,"\n")!=0;
}
static int send_rows(int owner,int ch,int source,int n) {
    int co=ConnectAttach(ND_LOCAL_NODE,owner,ch,_NTO_SIDE_CHANNEL,0);
    if (co<0) return 1;
    FILE *f=fopen(source ? "restored" : "original","r");
    if (!f) return 2;
    struct frame x={0};
    x.source=source;
    for (int i=0;i<n;i++) {
        char line[8192];
        if (!fgets(line,sizeof line,f) || decode(&x,line)) return 3;
        if (i==n/2) {
            if (ConnectDetach(co)<0) return 4;
            co=ConnectAttach(ND_LOCAL_NODE,owner,ch,_NTO_SIDE_CHANNEL,0);
            if (co<0) return 5;
        }
        x.id=i;
        if (transmit(co,&x,sizeof x,0)) return 6;
        if (i==0) {
            struct { struct frame f; unsigned extra; } more={x,0};
            if (transmit(co,&x,4,EINVAL) || transmit(co,&more,sizeof more,EINVAL)
                || transmit(co,&x,sizeof x,EALREADY)) return 7;
            x.id=2; /* missing predecessor */
            if (transmit(co,&x,sizeof x,EALREADY)) return 8;
            x.id=n;
            if (transmit(co,&x,sizeof x,ERANGE)) return 9;
            x.id=1; x.values[0]=UINT64_C(0x7ff8000000000000);
            if (transmit(co,&x,sizeof x,EDOM)) return 10;
        }
    }
    return fgetc(f)!=EOF || ferror(f) || fclose(f) || ConnectDetach(co)<0;
}
int main(void) {
    int n;
    FILE *f=fopen("previous","r");
    if (!f || fscanf(f,"%d",&n)!=1 || n<4 || n>CAP) return 11;
    for (int i=0;i<n;i++) for (int j=0;j<FIELDS;j++)
        if (fscanf(f,"%" SCNx64,&previous[i][j])!=1) return 12;
    if (fclose(f)) return 13;
    int owner=getpid(),ch=ChannelCreate(0);
    if (ch<0) return 14;
    pid_t pid[2];
    for (int i=0;i<2;i++) {
        pid[i]=fork();
        if (pid[i]<0) return 15;
        if (!pid[i]) _exit(send_rows(owner,ch,i,n));
    }
    printf("PIDS %d %d %d\n",owner,(int)pid[0],(int)pid[1]);
    unsigned next[2]={0,0},changes[2]={0,0};
    int first[2]={-1,-1};
    for (int step=0;step<2*(n+CONTROL);step++) {
        struct frame x={0};
        struct _msg_info info;
        if (deadline(_NTO_TIMEOUT_RECEIVE)<0) return 16;
        int id=MsgReceive(ch,&x,sizeof x,&info);
        if (id<=0) return 17;
        int err=0;
        if (info.msglen!=sizeof x || info.srcmsglen!=sizeof x) err=EINVAL;
        else if (x.source>=2 || info.pid!=pid[x.source] || x.id>=(unsigned)n) err=ERANGE;
        else if (x.id!=next[x.source]) err=EALREADY;
        else for (int i=0;i<FIELDS;i++) if (((x.values[i]>>52)&2047)==2047) err=EDOM;
        if (err) {
            printf("CONTROL %d %d %d\n",info.pid,(int)info.srcmsglen,err);
            if (MsgError(id,err)<0) return 18;
            continue;
        }
        if (!x.id) first[x.source]=id;
        unsigned notify=memcmp(x.values,previous[x.id],sizeof x.values)!=0;
        changes[x.source]+=notify;
        next[x.source]++;
        printf("FRAME %u %u %u",x.source,x.id,notify);
        for (int j=0;j<FIELDS;j++) printf(" %016" PRIx64,x.values[j]);
        puts("");
        /* Both senders must be attached and blocked on their first send before either
           can proceed. No sleep-based readiness test. */
        if (!x.id) {
            if (first[0]>0 && first[1]>0) {
                puts("BOTH_READY");
                for (int k=0;k<2;k++)
                    if (MsgReply(first[k],0,&changes[k],sizeof changes[k])<0) return 19;
            }
        } else if (MsgReply(id,0,&notify,sizeof notify)<0) return 20;
    }
    for (int s=0;s<2;s++) {
        int status;
        if (waitpid(pid[s],&status,0)!=pid[s] || !WIFEXITED(status)
            || WEXITSTATUS(status) || next[s]!=(unsigned)n) return 21;
        printf("RECONNECTED %d EXIT 0\n",pid[s]);
    }
    struct frame idle={0};
    uint64_t us=20000000;
    if (TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,NULL,&us,NULL)<0 ||
        MsgReceive(ch,&idle,sizeof idle,NULL)!=-1 || errno!=ETIMEDOUT) return 22;
    int co=ConnectAttach(ND_LOCAL_NODE,owner,ch,_NTO_SIDE_CHANNEL,0);
    if (co<0 || ChannelDestroy(ch)<0 || deadline(_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY)<0 ||
        MsgSend(co,&idle,sizeof idle,NULL,0)!=-1 || errno==ETIMEDOUT) return 23;
    printf("CLOSED %d\n",errno);
    printf("COMPLETE %u %u %u %u TIMEOUT\n",next[0],next[1],changes[0],changes[1]);
    return 0;
}
