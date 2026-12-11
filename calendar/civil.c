#include <string.h>
#include <time.h>

/* Full, zero-padded Gregorian date; the caller reads fields only on success. */
int parse_civil(const char *input, struct tm *result)
{
    if (strlen(input) != 10 || input[4] != '-' || input[7] != '-')
        return 0;
    for (int i = 0; i < 10; ++i)
        if (i != 4 && i != 7 && (input[i] < '0' || input[i] > '9'))
            return 0;

    struct tm parsed = {0};
    char *end = strptime(input, "%Y-%m-%d", &parsed);
    if (!end || *end != '\0')
        return 0;

    int year = parsed.tm_year + 1900;
    if (year < 2000 || year > 2399 || parsed.tm_mon < 0 || parsed.tm_mon > 11)
        return 0;
    const int leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    const int month_days[] = {31, 28 + leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (parsed.tm_mday < 1 || parsed.tm_mday > month_days[parsed.tm_mon])
        return 0;

    *result = parsed;
    return 1;
}
