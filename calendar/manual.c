#include <stdio.h>
#include <string.h>
#include <time.h>

/* A conventional developer-written UTC solution. Run with TZ=UTC0. */
int parse_civil(const char *input, struct tm *result)
{
    if (strlen(input) != 10 || input[4] != '-' || input[7] != '-')
        return 0;
    for (int i = 0; i < 10; ++i)
        if (i != 4 && i != 7 && (input[i] < '0' || input[i] > '9'))
            return 0;
    int year, month, day;
    if (sscanf(input, "%4d-%2d-%2d", &year, &month, &day) != 3 ||
        year < 2000 || year > 2399 || month < 1 || month > 12 || day < 1 || day > 31)
        return 0;
    struct tm date = {0};
    date.tm_year = year - 1900;
    date.tm_mon = month - 1;
    date.tm_mday = day;
    date.tm_hour = 12;
    if (mktime(&date) == (time_t)-1 || date.tm_year != year - 1900 ||
        date.tm_mon != month - 1 || date.tm_mday != day)
        return 0;
    date.tm_hour = 0;
    *result = date;
    return 1;
}
