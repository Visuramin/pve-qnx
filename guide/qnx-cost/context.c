/* MIT. See repository LICENSE. Read reviewed archive lines and call libc directly.
   Delimiter-invalid lines and nonnumeric tokens are retained in the log. */
#include <errno.h>
#include <fenv.h>
#include <float.h>
#include <inttypes.h>
#include <limits.h>
#include <locale.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>

int main(void) {
    struct utsname u;
    if (uname(&u)) return 2;
    printf("TARGET %s %s %s\n", u.sysname, u.release, u.machine);
    printf("BITS char=%d int=%zu long=%zu pointer=%zu double=%zu long_double=%zu\n",
        CHAR_BIT, sizeof(int)*CHAR_BIT, sizeof(long)*CHAR_BIT, sizeof(void *)*CHAR_BIT,
        sizeof(double)*CHAR_BIT, sizeof(long double)*CHAR_BIT);
    printf("FLOAT radix=%d mant=%d eval=%d nearest=%d decimal=%s\n",
        FLT_RADIX, DBL_MANT_DIG, FLT_EVAL_METHOD, fegetround() == FE_TONEAREST,
        localeconv()->decimal_point);
    printf("FEATURE c=%ld xopen=%ld", (long)__STDC_VERSION__, (long)_XOPEN_SOURCE);
#ifdef __QNXNTO__
    printf(" __QNXNTO__ __QNX__=%d", __QNX__);
#endif
#ifdef _QNX_SOURCE
    printf(" _QNX_SOURCE");
#endif
#ifdef __linux__
    printf(" __linux__");
#endif
#ifdef __GLIBC__
    printf(" glibc=%d.%d", __GLIBC__, __GLIBC_MINOR__);
#endif
    printf("\nLOCALE %s\n", setlocale(LC_NUMERIC,NULL));
    char line[256];
    int i = 0;
    while (fgets(line, sizeof line, stdin)) {
        char *start = line;
        for (int col = 0; col < 3; ++col) {
            char *sep = strchr(start, '|');
            if (!sep) {
                printf("SHORT %d %d\n", i, col);
                break;
            }
            *sep = 0;
            char *end = NULL;
            errno = 0;
            double x = strtod(start, &end);
            int err = errno;
            uint64_t word;
            _Static_assert(sizeof word == sizeof x, "expected 64-bit double");
            memcpy(&word, &x, sizeof word);
            printf("OBS %d %d %016" PRIx64 " %td %d %d\n",
                   i, col, word, end-start, err, !!isfinite(x));
            start = sep+1;
        }
        ++i;
    }
    return ferror(stdin) || fflush(stdout) || i != 120 ? 3 : 0;
}
