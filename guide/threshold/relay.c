/* MIT. Real message/reply experiment for the local QNX x86-64 guest.
 * Each input file has one column group: the sender sees hex words from the
 * client, the receiver sees only the relational rule for each message. */
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/wait.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>
#include <unistd.h>
#include <string.h>
#include <errno.h>
enum { LENGTH = 112 };
struct packet { uint32_t id, valid; uint64_t bits; };
static int limit(int f, uint64_t t) { return TimerTimeout(CLOCK_MONOTONIC, f, NULL, &t, NULL); }
static uint64_t stamp(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return 0;
    return (uint64_t)t.tv_sec*1000000000u + t.tv_nsec;
}
static int send_one(int co, const struct packet *p, size_t n, int error) {
    int reply = -8;
    if (limit(_NTO_TIMEOUT_SEND|_NTO_TIMEOUT_REPLY,4000000000u)<0) return 5;
    int rc = MsgSend(co,p,n,&reply,sizeof reply);
    if (error) return rc == -1 && errno == error ? 0:6;
    return rc == 0 && reply >= -1 && reply <= 1 ? 0:7;
}
static int sender(pid_t parent, int ch, const char *file) {
    int co=ConnectAttach(ND_LOCAL_NODE,parent,ch,_NTO_SIDE_CHANNEL,0);
    FILE *f=fopen(file,"r");
    if (co<0 || !f) return 9;
    char s[120];
    uint64_t delays[LENGTH];
    for (unsigned i=0;i<LENGTH;i++) {
        struct packet p={i,1,0};
        if (!fgets(s,sizeof s,f)) return 10;
        if (!strncmp(s,"ERR ",4)) p.valid=0;
        else if (strlen(s)!=17 || sscanf(s,"%16" SCNx64,&p.bits)!=1) return 11;
        uint64_t a=stamp();
        if (send_one(co,&p,sizeof p,0)) return 12;
        uint64_t b=stamp();
        if (!a || b<a) return 13;
        delays[i]=b-a;
        if (i==0) {
            if (send_one(co,&p,4,EINVAL) || send_one(co,&p,sizeof p,EALREADY)) return 14;
            p.id=3;
            if (send_one(co,&p,sizeof p,ERANGE)) return 15;
            p.id=1; p.valid=2;
            if (send_one(co,&p,sizeof p,EDOM)) return 16;
        }
    }
    if(fgetc(f)!=EOF || ferror(f) || fclose(f)) return 17;
    if(ConnectDetach(co)<0) return 18;
    for(unsigned i=0;i<LENGTH;i++) printf("RT %u %" PRIu64 "\n",i,delays[i]);
    return fflush(stdout)!=0;
}
static int receiver(int ch,pid_t child) {
    FILE *rules=fopen("rules","r");
    if(!rules) return 19;
    unsigned next=0,nerr=0;
    char line[80];
    int answer[LENGTH];
    uint64_t bits[LENGTH];
    const int expected[]={EINVAL,EALREADY,ERANGE,EDOM};
    while(next<LENGTH) {
        struct packet p={0};
        struct _msg_info info;
        if(limit(_NTO_TIMEOUT_RECEIVE,4000000000u)<0) return 20;
        int rc=MsgReceive(ch,&p,sizeof p,&info);
        if(rc<=0 || info.pid!=child) return 21;
        int bad=(info.msglen!=sizeof p || info.srcmsglen!=sizeof p)?EINVAL:
                p.id<next?EALREADY:p.id>next?ERANGE:p.valid>1?EDOM:0;
        if(bad) {
            if(next!=1 || nerr>=4 || expected[nerr++]!=bad || MsgError(rc,bad)<0) return 22;
            continue;
        }
        char op; unsigned t;
        if(!fgets(line,sizeof line,rules) || sscanf(line,"%c %u",&op,&t)!=2 ||
                (op!='<' && op!='>')) return 23;
        double d;
        memcpy(&d,&p.bits,8);
        int reply=p.valid ? (op=='<'? d<=t : d>=t) : -1;
        answer[next]=reply;bits[next++]=p.bits;
        if(MsgReply(rc,0,&reply,sizeof reply)<0) return 24;
    }
    if(nerr!=4 || fgetc(rules)!=EOF || ferror(rules) || fclose(rules)) return 25;
    struct packet p;
    if(limit(_NTO_TIMEOUT_RECEIVE,20000000u)<0 ||
       MsgReceive(ch,&p,sizeof p,NULL)!=-1 || errno!=ETIMEDOUT) return 26;
    for(unsigned i=0;i<LENGTH;i++) printf("RX %u %016" PRIx64 " %d\n",i,bits[i],answer[i]);
    puts("SHORT DUPLICATE ORDER STATE TIMEOUT OK");
    return 0;
}
int main(int argc,char **argv) {
    struct timespec res;
    if(argc!=2 || clock_getres(CLOCK_MONOTONIC,&res)) return 1;
    int ch=ChannelCreate(0);
    pid_t me=getpid();
    if(ch<0) return 2;
    pid_t child=fork();
    if(child<0) return 3;
    if(!child) _exit(sender(me,ch,argv[1]));
    printf("CLOCK %ld %ld PIDS %d %d\n",(long)res.tv_sec,(long)res.tv_nsec,(int)me,(int)child);
    int rc=receiver(ch,child), status=0;
    ChannelDestroy(ch);
    if(waitpid(child,&status,0)!=child || rc || !WIFEXITED(status) || WEXITSTATUS(status)){
        fprintf(stderr,"parent %d child %d\n",rc,status);return 30;
    }
    puts("CLOSED");
    return 0;
}
