/* MIT. See repository LICENSE. Runs only fresh, locally built archive binaries.
   Compare clean executable runs in an empty scratch directory, without hooks. */
#ifdef __linux__
#define _GNU_SOURCE
#endif
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <inttypes.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/wait.h>
#include <sys/resource.h>
#include <sys/stat.h>
#ifdef __QNXNTO__
#include <devctl.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <sys/mman.h>
#include <sys/procfs.h>
#endif

static void die(const char *what) {
    perror(what);
    exit(2);
}
static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) die("monotonic");
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static const char *apps[] = {"./native", "./trial"};
static const char *refs[] = {"ref0", "ref1"};

static void memory_sample(int which, pid_t child) {
    char path[80];
#ifdef __QNXNTO__
    snprintf(path, sizeof path, "/proc/%d/as", (int)child);
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        printf("UNAVAILABLE %d open %d\n", which, errno);
        return;
    }
    procfs_asinfo a = {0};
    int status = devctl(fd, DCMD_PROC_ASINFO, &a, sizeof a, NULL);
    printf("ASINFO %d %d %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
           which, status, (uint64_t)a.rss, (uint64_t)a.as_used,
           (uint64_t)a.map_private, (uint64_t)a.map_shared);
    procfs_mapinfo maps[512];
    int count = 0;
    status = devctl(fd, DCMD_PROC_PAGEDATA, maps, sizeof maps, &count);
    if (!status && count > 0 && count < 512) {
        uint64_t total = 0, mapped = 0, stack = 0, used = 0;
        for (int i = 0; i < count; ++i) {
            uint64_t size = maps[i].size;
            total += size;
            if (maps[i].flags & PG_HWMAPPED) mapped += size;
            if (maps[i].flags & MAP_STACK) {
                stack += size;
                if (maps[i].flags & PG_HWMAPPED) used += size;
            }
        }
        printf("PAGES %d %d %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                which, count, total, mapped, stack, used);
    } else printf("UNAVAILABLE %d pagedata %d %d\n", which, status, count);
    close(fd);
#elif defined(__linux__)
    char line[512];
    snprintf(path, sizeof path, "/proc/%d/status", (int)child);
    FILE *f = fopen(path, "r");
    if (!f) die("status");
    while (fgets(line, sizeof line, f))
        if (!strncmp(line, "VmRSS:", 6) || !strncmp(line, "VmHWM:", 6) ||
            !strncmp(line, "VmStk:", 6) || !strncmp(line, "VmSize:", 7))
            printf("LINUX %d %s", which, line);
    fclose(f);
    snprintf(path, sizeof path, "/proc/%d/smaps", (int)child);
    f = fopen(path, "r");
    if (!f) die("smaps");
    int stack = 0;
    while (fgets(line, sizeof line, f)) {
        if (strstr(line, "[stack]")) stack = 1;
        if (stack && !strncmp(line, "Rss:", 4)) {
            printf("LINUX %d stack_%s", which, line);
            break;
        }
    }
    fclose(f);
#endif
}

static void compare(int which) {
    FILE *a = fopen(refs[which], "rb");
    FILE *b = fopen("sample", "rb");
    if (!a || !b) die("compare");
    int ch, count = 0;
    do {
        ch = fgetc(a);
        if (ch != fgetc(b)) {
            fputs("Different output\n", stderr);
            exit(3);
        }
        count += ch == '\n';
    } while (ch != EOF);
    if (count != 120 || ferror(a) || ferror(b)) die("required 120 complete rows");
    fclose(a);
    fclose(b);
}

static void feed_then_sample(int which, pid_t pid, int fd) {
    int input = open("inputs", O_RDONLY);
    if (input == -1) die("inputs");
    char part[1024];
    ssize_t n;
    while ((n = read(input, part, sizeof part)) > 0)
        if (write(fd, part, (size_t)n) != n) die("feed");
    if (n < 0) die("read");
    close(input);
    /* Keep stdin open. Sample after a settle interval, before releasing EOF. */
    const struct timespec settle = {0, 150000000};
    if (nanosleep(&settle, NULL)) die("settle");
    if (waitpid(pid, NULL, WNOHANG)) die("process not running");
    struct stat st;
    if (stat("sample", &st)) die("output");
    printf("BEFORE_EOF %d %lld\n", which, (long long)st.st_size);
    memory_sample(which, pid);
    close(fd);
}

/* -2 is an untimed memory sample. -1 is an untimed warmup. */
static void run(int which, int round) {
    int input[2] = {-1, -1};
    if (round == -2) {
        if (pipe(input)) die("pipe");
    } else {
        input[0] = open("inputs", O_RDONLY);
        if (input[0] < 0) die("inputs");
    }
    int output = open("sample", O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (output < 0) die("sample");
    uint64_t start = now();
    pid_t pid = fork();
    if (pid < 0) die("fork");
    if (!pid) {
        if (dup2(input[0], 0) < 0 || dup2(output, 1) < 0) _exit(125);
        close(input[0]);
        if (input[1] >= 0) close(input[1]);
        close(output);
        execl(apps[which], apps[which], (char *)NULL);
        _exit(126);
    }
    close(output);
    close(input[0]);
    if (round == -2) feed_then_sample(which, pid, input[1]);
    int status;
    struct rusage u = {0};
    if (wait4(pid, &status, 0, &u) != pid) die("wait4");
    uint64_t elapsed = now() - start;
    if (!WIFEXITED(status) || WEXITSTATUS(status)) die("child failed");
    compare(which);
    printf("RUN %d %d %" PRIu64 " %ld 0 120\n", round, which, elapsed, (long)u.ru_maxrss);
}

int main(void) {
    struct timespec res;
    if (clock_getres(CLOCK_MONOTONIC, &res)) die("resolution");
    printf("CLOCK %ld %ld\n", (long)res.tv_sec, res.tv_nsec);
    run(0, -1);
    run(1, -1);
    for (int round = 0; round < 18; ++round) {
        run(round % 2, round);
        run(1 - round % 2, round);
    }
    run(0, -2);
    run(1, -2);
    return fflush(stdout) ? 4 : 0;
}
