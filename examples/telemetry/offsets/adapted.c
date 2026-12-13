/* PVE adaptation: selected decimal conversion. */
#include "exact.h"
#line 1 "reading.c"
/* Classify a signed offset against an inclusive +/-384.941 mm band. */
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int read_offset(const char *line) {
    const double limit = 0x1.80f0e56041893p+8; /* nearest binary64 to 384.941 */
    char *end;
    errno = 0;
    double value = pve_exact(line, &end);
    int error = errno;
    const char *status = "INVALID";
    if (end != line && !error && isfinite(value) && !strcmp(end, " mm")) {
        status = value < -limit ? "LOW" : value > limit ? "HIGH" : "IN";
    }
    uint64_t word;
    _Static_assert(sizeof word == sizeof value, "requires binary64");
    memcpy(&word, &value, sizeof word);
    return printf("%s %016" PRIx64 " %td %d\n", status, word, end - line, error);
}

int main(void) {
    char line[128];
    while (fgets(line, sizeof line, stdin)) {
        size_t n = strcspn(line, "\r\n");
        if (!line[n] && !feof(stdin)) return 2;
        line[n] = '\0';
        if (read_offset(line) < 0) return 3;
    }
    return ferror(stdin) || fflush(stdout) ? 1 : 0;
}
