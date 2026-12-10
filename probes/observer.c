#define _XOPEN_SOURCE 700
#include <errno.h>
#include <locale.h>
#include <stddef.h>
#include <stdio.h>
#include <time.h>

struct query {
    const char *input;
    const char *format;
    int initial_state;
};
#include "queries.inc"

int main(void) {
    if (setlocale(LC_ALL, "C") == NULL) return 2;
    for (size_t i = 0; i < sizeof queries / sizeof queries[0]; ++i) {
        const struct query *q = &queries[i];
        if (q->initial_state != 0) return 2;
        for (int seed = 0; seed < 2; ++seed) {
            struct tm value = {0};
            value.tm_isdst = -1;
            errno = seed ? EDOM : 0;
            char *end = strptime(q->input, q->format, &value);
            int error = errno;
            ptrdiff_t consumed = end ? end - q->input : -1;
            printf("%zu %d 0 %td %d %d %d %d %d %d %d %d %d %d\n",
                   i, seed, consumed, error, value.tm_sec, value.tm_min,
                   value.tm_hour, value.tm_mday, value.tm_mon, value.tm_year,
                   value.tm_wday, value.tm_yday, value.tm_isdst);
        }
    }
    return fflush(stdout) == 0 ? 0 : 1;
}
