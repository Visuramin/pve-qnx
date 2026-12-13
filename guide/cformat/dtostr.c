/* PVE exercise for an unmodified Jansson library entry point. */
#include "jansson_private.h"
#include <errno.h>
#include <fenv.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include "cases.h"

int main(void) {
    for (size_t i = 0; i < sizeof cases / sizeof *cases; ++i) {
        char buffer[512];
        double x;
        memcpy(&x, &cases[i].bits, sizeof x);
        if (feclearexcept(FE_ALL_EXCEPT)) return 2;
        errno = EDOM;
        int n = jsonp_dtostr(buffer, sizeof buffer, x, cases[i].precision);
        int e = errno, flags = fetestexcept(FE_ALL_EXCEPT);
        if (n < 0 || n >= (int)sizeof buffer) return 3;
        printf("%zu %016" PRIx64 " %d %d %d %x [%.*s]\n", i, cases[i].bits,
               cases[i].precision, n, e, flags, n, buffer);
    }
    return fflush(stdout) != 0;
}
