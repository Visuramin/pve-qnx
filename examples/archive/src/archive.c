/* Reconcile two JSON numeric fields and one serial field to a binary snapshot. */
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include "serial.h"
#include "cJSON.h"
#include "parson.h"

static uint64_t word(double d)
{
    uint64_t bits;
    _Static_assert(sizeof bits == sizeof d, "expected binary64");
    memcpy(&bits, &d, sizeof d);
    return bits;
}

static int audit(char *line)
{
    char *first = line, *second = strchr(line, '|');
    if (!second) return 0;
    *second++ = 0;
    char *third = strchr(second, '|');
    if (!third) return 0;
    *third++ = 0;
    char *snapshot = strchr(third, '|');
    if (!snapshot) return 0;
    *snapshot++ = 0;
    if (strlen(snapshot) != 48 || strspn(snapshot, "0123456789abcdef") != 48) return 0;
    double z;
    if (!read_serial(third, &z)) return 0;
    cJSON *a = cJSON_ParseWithOpts(first, NULL, 1);
    JSON_Value *b = json_parse_string(second);
    int valid = cJSON_IsNumber(a) && b && json_value_get_type(b) == JSONNumber;
    if (valid) {
        double x = cJSON_GetNumberValue(a), y = json_value_get_number(b);
        valid = isfinite(x) && isfinite(y);
        if (valid) {
            char key[49];
            int count = snprintf(key, sizeof key, "%016" PRIx64 "%016" PRIx64 "%016" PRIx64,
                                 word(x), word(y), word(z));
            valid = count == 48;
            if (valid) printf("%s %.16s %.16s %.16s\n",
                              strcmp(key, snapshot) ? "CHANGED" : "MATCH", key, key+16, key+32);
        }
    }
    cJSON_Delete(a);
    if (b) json_value_free(b);
    return valid;
}

int main(void)
{
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        size_t n = strcspn(line, "\r\n");
        if (!line[n] && !feof(stdin)) return 2;
        line[n] = 0;
        if (!audit(line)) puts("INVALID");
    }
    return ferror(stdin) || fflush(stdout) ? 1 : 0;
}
