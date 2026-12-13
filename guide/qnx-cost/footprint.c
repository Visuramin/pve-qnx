/* MIT. See repository LICENSE. Sample our own child on QNX at input milestones.
   Sampling is separate from timing. Never interpret a sample as a true peak. */
#include <sys/procfs.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <devctl.h>
#include <unistd.h>
#include <inttypes.h>
#include <fcntl.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static void fail(const char *what) {
    perror(what);
    exit(2);
}
static void sample(int variant, pid_t pid, int sent) {
    const struct timespec settle = {0, 30000000};
    if (nanosleep(&settle, NULL) || waitpid(pid, NULL, WNOHANG)) fail("settle");
    char path[80];
    snprintf(path, sizeof path, "/proc/%d/as", (int)pid);
    int fd = open(path, O_RDONLY);
    if (fd < 0) fail("open");
    procfs_asinfo a = {0};
    procfs_mapinfo m[512];
    int n = 0;
    if (devctl(fd, DCMD_PROC_ASINFO, &a, sizeof a, NULL) ||
        devctl(fd, DCMD_PROC_PAGEDATA, m, sizeof m, &n) || n <= 0 || n >= 512)
        fail("incomplete sample");
    uint64_t resident = 0, modified = 0, referenced = 0;
    for (int i = 0; i < n; ++i) {
        if (!(m[i].flags & MAP_STACK)) continue;
        if (m[i].flags & PG_HWMAPPED) resident += m[i].size;
        if (m[i].flags & PG_MODIFIED) modified += m[i].size;
        if (m[i].flags & PG_REFERENCED) referenced += m[i].size;
    }
    printf("POINT %d %d %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
        variant, sent, (uint64_t)a.rss, resident, modified, referenced);
    close(fd);
}
static void monitor(int variant) {
    int q[2];
    if (pipe(q)) fail("pipe");
    pid_t child = fork();
    if (child < 0) fail("fork");
    if (!child) {
        const char *app = variant ? "./trial" : "./native";
        int out = open(variant ? "out1" : "out0", O_WRONLY | O_CREAT | O_TRUNC, 0600);
        if (out < 0 || dup2(q[0],0) < 0 || dup2(out,1) < 0) _exit(3);
        close(q[0]);
        close(q[1]);
        close(out);
        execl(app, app, (char *)NULL);
        _exit(4);
    }
    close(q[0]);
    FILE *f = fopen("inputs", "r");
    if (!f) fail("input");
    sample(variant, child, 0);
    char line[256];
    int n = 0;
    while (fgets(line, sizeof line, f)) {
        size_t len = strlen(line);
        if (write(q[1], line, len) != (ssize_t)len) fail("write");
        if (!(++n % 12)) sample(variant, child, n);
    }
    close(q[1]);
    int status;
    if (ferror(f) || fclose(f) || n != 120 || waitpid(child, &status, 0) != child ||
        !WIFEXITED(status) || WEXITSTATUS(status)) fail("incomplete run");
}
int main(void) {
    monitor(0);
    monitor(1);
    return fflush(stdout) ? 5 : 0;
}
