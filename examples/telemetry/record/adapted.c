/* PVE adaptation: selected decimal conversion. */
#include "exact.h"
#line 1 "pairs.c"
/* One line per CSV observation. Retain both binary64 readings for exact replay. */
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <math.h>
#include <inttypes.h>
#include <string.h>

static uint64_t bits(double value)
{
    uint64_t word;
    _Static_assert(sizeof word == sizeof value, "expected 64-bit double");
    memcpy(&word, &value, sizeof word);
    return word;
}

static int record(const char *row)
{
    char *comma, *end;
    errno = 0;
    double start = pve_exact(row, &comma);
    if (comma == row || *comma != ',' || errno || !isfinite(start)) return 0;
    const char *next = comma + 1;
    errno = 0;
    double finish = pve_exact(next, &end);
    if (end == next || *end || errno || !isfinite(finish)) return 0;
    const char *trend = finish > start ? "UP" : finish < start ? "DOWN" : "EVEN";
    printf("%s %016" PRIx64 " %016" PRIx64 "\n", trend, bits(start), bits(finish));
    return 1;
}

int main(void)
{
    char row[256];
    while (fgets(row, sizeof row, stdin)) {
        size_t n = strcspn(row, "\r\n");
        if (!row[n] && !feof(stdin)) return 2;
        row[n] = 0;
        if (!record(row)) puts("INVALID");
    }
    return ferror(stdin) || fflush(stdout) ? 1 : 0;
}
