/* MIT. Compare fresh CLI processes with their own untimed reference stdout. */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdint.h>
#include <inttypes.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <time.h>
#include <string.h>
#include <errno.h>
enum { N=24, LEN=4096 };
static char input[N][LEN],reference[2][N][LEN];
static uint64_t tick(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) exit(2);
    return (uint64_t)t.tv_sec*1000000000ULL+t.tv_nsec;
}
static void lines(const char *name,char data[N][LEN]) {
    FILE *f=fopen(name,"r");
    if (!f) exit(3);
    for(int i=0;i<N;i++)
        if(!fgets(data[i],LEN,f) || !strchr(data[i],'\n')) exit(4);
    if(fgetc(f)!=EOF || ferror(f) || fclose(f)) exit(5);
}
static uint64_t batch(int arm,int loops,int phase,int pair) {
    uint64_t start=tick();
    for (int i=0;i<loops;i++) {
        FILE *f=fopen("one","w");
        if (!f || fputs(input[i%N],f)<0 || fclose(f)) exit(6);
        pid_t pid=fork();
        if(pid<0)exit(7);
        if(!pid) {
            if(!freopen("one","r",stdin) || !freopen("answers","a",stdout)) _exit(8);
            execl(arm ? "./fixed":"./native",arm ? "fixed":"native","--env",(char *)0);
            _exit(9);
        }
        int code;
        if(waitpid(pid,&code,0)!=pid || !WIFEXITED(code) || WEXITSTATUS(code))exit(10);
    }
    uint64_t dt=tick()-start;
    FILE *f=fopen("answers","r");
    if(!f)exit(11);
    char temp[LEN];
    for(int i=0;i<loops;i++) {
        const char *line=reference[arm][i%N];
        /* The upstream CLI emits no newline. The reference uses one as a separator. */
        size_t bytes=strlen(line)-1;
        if(!bytes || fread(temp,1,bytes,f)!=bytes || memcmp(temp,line,bytes))exit(12);
    }
    if(fgetc(f)!=EOF || ferror(f) || fclose(f) || unlink("answers"))exit(13);
    printf("%d %d %d %d %" PRIu64 "\n",phase,pair,arm,loops,dt);
    fflush(stdout);
    return dt;
}
int main(void) {
    struct timespec t;
    if(clock_getres(CLOCK_MONOTONIC,&t) || t.tv_sec) return 14;
    printf("CLOCK %ld\n",(long)t.tv_nsec);
    fflush(stdout);
    lines("work",input);
    lines("ref0",reference[0]);
    lines("ref1",reference[1]);
    int loops=N;
    for (;;) {
        uint64_t a=batch(0,loops,0,-1),b=batch(1,loops,0,-1);
        uint64_t threshold=(uint64_t)t.tv_nsec*150;
        if(a>=threshold && b>=threshold)break;
        if(loops>=384)return 15;
        loops*=2;
    }
    for(int i=0;i<18;i++){
        batch(i%2,loops,1,i);
        batch(1-i%2,loops,1,i);
    }
    return 0;
}
