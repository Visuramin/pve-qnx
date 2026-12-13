/* PVE adaptation: selected decimal conversion. */
#include "exact.h"
#line 1 "src/serial.c"
#include <errno.h>
#include <stdlib.h>
#include <math.h>
#include "serial.h"

int read_serial(const char *text, double *value)
{
#ifdef CHOOSE_AT_RUNTIME
    double (*read_number)(const char *, char **) = strtod;
    if (*text == 'x') return 0;
#else
    double (*const read_number)(const char *, char **) = strtod;
#endif
    char *end;
    errno = 0;
    double z = pve_exact(text, &end);
    if (text == end || *end || errno || !isfinite(z)) return 0;
    *value = z;
    return 1;
}
