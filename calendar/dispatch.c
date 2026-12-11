#include <stdio.h>
#include <string.h>
#include <time.h>

int parse_civil(const char *input, struct tm *result);

/* A maintenance desk routes weekend requests to an on-call queue. */
static void route(const char *input)
{
    struct tm date;
    if (!parse_civil(input, &date)) {
        printf("%s REJECT\n", input);
        return;
    }
    const char *queue = date.tm_wday == 0 || date.tm_wday == 6 ? "ON_CALL" : "DESK";
    printf("%s %s %d %d\n", input, queue, date.tm_wday, date.tm_yday);
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "--sweep") == 0) {
        char input[16];
        for (int year = 2000; year <= 2399; ++year)
            for (int month = 1; month <= 12; ++month)
                for (int day = 1; day <= 31; ++day) {
                    snprintf(input, sizeof input, "%04d-%02d-%02d", year, month, day);
                    route(input);
                }
    } else {
        if (argc < 2) {
            fputs("Usage: dispatch DATE... | --sweep\n", stderr);
            return 2;
        }
        for (int i = 1; i < argc; ++i)
            route(argv[i]);
    }
    return fflush(stdout) == EOF;
}
