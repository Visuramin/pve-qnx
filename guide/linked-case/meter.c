#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "router.h"
#include "setup.h"

static const char *mark(const char *s, volatile int *hits) {
    ++*hits;
    return s;
}
static double left(const char *s, char **end, volatile int *hits) {
    Reader const read_left = provider((*hits)++);
    return read_left(mark(s, hits), end);
}
static double right(const char *s, char **end, volatile int *hits) {
    Reader const read_right = provider((*hits)++);
    return read_right(mark(s, hits), end);
}
static unsigned long long bits(double value) {
    uint64_t x;
    memcpy(&x, &value, sizeof x);
    return (unsigned long long)x;
}
int main(void) {
    char line[512];
    while (fgets(line, sizeof line, stdin)) {
        char *sep = strchr(line, '|'), *a, *b;
        if (!sep) return 2;
        *sep++ = 0;
        sep[strcspn(sep, "\r\n")] = 0;
        volatile int hits = 0;
        double x = left(line, &a, &hits);
        double y = right(sep, &b, &hits);
        if (hits != 4) return 3;
        if (*a || a == line || *b || b == sep) {
            printf("%d REJECT %d\n", BASE + ROLE, hits);
        } else {
            printf("%d STORE %016llx %016llx %ld %ld %d\n",
                   BASE + ROLE, bits(x), bits(y), (long)(a-line), (long)(b-sep), hits);
        }
    }
    return ferror(stdin) ? 4 : 0;
}
