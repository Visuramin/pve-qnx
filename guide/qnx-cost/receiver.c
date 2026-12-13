/* MIT. See repository LICENSE. QNX-only, local ABI.
   The sender reads real clean CLI output. The receiver has its own snapshot.
   It never trusts the sender's MATCH or CHANGED decision. */
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/wait.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

enum { INVALID, MATCH, CHANGED, ROWS = 120 };
struct frame {
    uint32_t id, state;
    uint64_t value[3];
};
static int limit(int flags, uint64_t ns) {
    return TimerTimeout(CLOCK_MONOTONIC, flags, NULL, &ns, NULL);
}
static int transmit(pid_t owner, int ch, const char *results) {
    int co = ConnectAttach(ND_LOCAL_NODE, owner, ch, _NTO_SIDE_CHANNEL, 0);
    if (co < 0) return 2;
    FILE *f = fopen(results, "r");
    if (!f) return 3;
    char line[128];
    for (unsigned int i = 0; i < ROWS; ++i) {
        struct frame sent = {i, INVALID, {0}};
        if (!fgets(line, sizeof line, f)) return 4;
        if (strcmp(line, "INVALID\n")) {
            char label[10], extra;
            if (sscanf(line, "%9s %16" SCNx64 " %16" SCNx64 " %16" SCNx64 " %c",
                       label, &sent.value[0], &sent.value[1], &sent.value[2], &extra) != 4)
                return 5;
            if (!strcmp(label, "MATCH")) sent.state = MATCH;
            else if (!strcmp(label, "CHANGED")) sent.state = CHANGED;
            else return 6;
        }
        uint32_t reply = UINT32_MAX;
        if (limit(_NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, 4000000000u) < 0 ||
            MsgSend(co, &sent, sizeof sent, &reply, sizeof reply) != 0 ||
            reply != sent.state) return 7;
    }
    if (fgetc(f) != EOF || ferror(f) || fclose(f)) return 8;
    /* A truncated frame cannot describe three values. */
    uint32_t malformed = ROWS;
    if (limit(_NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, 4000000000u) < 0 ||
        MsgSend(co, &malformed, sizeof malformed, NULL, 0) != -1 || errno != EINVAL)
        return 9;
    return ConnectDetach(co) < 0 ? 10 : 0;
}
static int process(int ch, pid_t sender) {
    FILE *f = fopen("inputs", "r");
    if (!f) return 11;
    char input[256];
    for (unsigned int i = 0; i <= ROWS; ++i) {
        struct frame data = {0};
        struct _msg_info info;
        if (limit(_NTO_TIMEOUT_RECEIVE, 4000000000u) < 0) return 12;
        int id = MsgReceive(ch, &data, sizeof data, &info);
        if (id <= 0 || info.pid != sender) return 13;
        if (info.msglen != sizeof data || info.srcmsglen != sizeof data) {
            if (MsgError(id, EINVAL) < 0 || i != ROWS || info.msglen != sizeof(uint32_t) ||
                info.srcmsglen != sizeof(uint32_t)) return 14;
            puts("TRUNCATED EINVAL");
            break;
        }
        if (data.id != i || i == ROWS || !fgets(input, sizeof input, f)) return 15;
        uint32_t decision = INVALID;
        if (data.state == INVALID) {
            if (data.value[0] || data.value[1] || data.value[2]) return 16;
            printf("%u INVALID\n", i);
        } else {
            char key[49];
            int n = snprintf(key, sizeof key, "%016" PRIx64 "%016" PRIx64 "%016" PRIx64,
                             data.value[0], data.value[1], data.value[2]);
            char *snapshot = strrchr(input, '|');
            if (n != 48 || !snapshot || strlen(++snapshot) != 49 || snapshot[48] != '\n' ||
                strspn(snapshot, "0123456789abcdef") != 48) return 17;
            decision = memcmp(snapshot, key, 48) ? CHANGED : MATCH;
            printf("%u %s %.16s %.16s %.16s\n", i,
                   decision == MATCH ? "MATCH" : "CHANGED", key, key+16, key+32);
        }
        if (decision != data.state || MsgReply(id, 0, &decision, sizeof decision) < 0)
            return 18;
    }
    if (fgetc(f) != EOF || ferror(f) || fclose(f)) return 19;
    return 0;
}
static int one(int variant) {
    int ch = ChannelCreate(0);
    if (ch < 0) return 20;
    pid_t owner = getpid();
    if (fflush(stdout)) return 21;
    pid_t child = fork();
    if (child < 0) return 22;
    if (!child) _exit(transmit(owner, ch, variant ? "ref1" : "ref0"));
    printf("BEGIN %d %d %d\n", variant, (int)owner, (int)child);
    int rc = process(ch, child), status;
    ChannelDestroy(ch);
    if (waitpid(child, &status, 0) != child || !WIFEXITED(status) || WEXITSTATUS(status)) {
        fprintf(stderr, "Receiver %d or sender failed\n", rc);
        return 23;
    }
    if (rc) return rc;
    /* A new empty channel avoids confusing a detach pulse with a message. */
    ch = ChannelCreate(0);
    struct frame f;
    if (ch < 0 || limit(_NTO_TIMEOUT_RECEIVE, 20000000) < 0 ||
        MsgReceive(ch, &f, sizeof f, NULL) != -1 || errno != ETIMEDOUT) return 24;
    puts("EMPTY ETIMEDOUT");
    return ChannelDestroy(ch) < 0 ? 25 : 0;
}
int main(void) {
    int rc = one(0);
    if (!rc) rc = one(1);
    if (rc) fprintf(stderr, "Archive IPC error %d\n", rc);
    return fflush(stdout) ? 26 : rc;
}
