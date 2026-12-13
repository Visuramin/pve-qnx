/* PVE C API exercise. Both builds use the same input array. */
#include <errno.h>
#include <fenv.h>
#include <inttypes.h>
#include <locale.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef CANDIDATE
#include "cformat.h"
#define FORMAT pve_c_snprintf
#else
#define FORMAT snprintf
#endif
#include "samples.h"

enum { SPACE = 512 };
static int calls[6];
static char *dest(char *s) { ++calls[0]; return s; }
static size_t cap(size_t n) { ++calls[1]; return n; }
static const char *form(const char *s) { ++calls[2]; return s; }
static int width(int n) { ++calls[3]; return n; }
static int places(int n) { ++calls[4]; return n; }
static double value(double x) { ++calls[5]; return x; }

static int once(char *out, size_t limit, const sample *s, double x) {
    int n;
    memset(calls, 0, sizeof calls);
    switch (s->stars) {
        case 3: n = FORMAT(dest(out), cap(limit), form(s->spec), width(s->w),
                           places(s->p), value(x)); break;
        case 2: n = FORMAT(dest(out), cap(limit), form(s->spec), places(s->p), value(x)); break;
        case 1: n = FORMAT(dest(out), cap(limit), form(s->spec), width(s->w), value(x)); break;
        default: n = FORMAT(dest(out), cap(limit), form(s->spec), value(x)); break;
    }
    if (calls[0] != 1 || calls[1] != 1 || calls[2] != 1 || calls[3] != (s->stars & 1)
            || calls[4] != (s->stars >> 1) || calls[5] != 1) return -2;
    return n;
}

static int exercise(size_t i, const sample *s, int mode) {
    double x;
    memcpy(&x, &s->bits, sizeof x);
    char full[SPACE + 2], buf[SPACE + 2];
    memset(full, '~', sizeof full);
    if (fesetround(mode) || fegetround() != mode || feclearexcept(FE_ALL_EXCEPT)
        || feraiseexcept(FE_INVALID)) return 10;
    int before = fetestexcept(FE_ALL_EXCEPT);
    errno = EDOM;
    int n = once(full+1, SPACE, s, x);
    int err = errno, flags = fetestexcept(FE_ALL_EXCEPT);
    if (n < 0 || n >= SPACE || full[n+1] || full[0] != '~' || full[SPACE+1] != '~'
            || fegetround() != mode) return 11;
    int limits[] = {0, 0, 1, n+1, n, 4}, mask = 0, effects = 0;
    int lengths[6];
    for (int j = 0; j < 6; ++j) {
        int len = limits[j];
        memset(buf, '~', sizeof buf);
        if (feclearexcept(FE_ALL_EXCEPT) || feraiseexcept(FE_INVALID)) return 12;
        errno = EDOM;
        lengths[j] = once(j ? buf+1 : NULL, (size_t)len, s, x);
        if (errno != EDOM || fetestexcept(FE_ALL_EXCEPT) != before || fegetround() != mode)
            effects |= 1 << j;
        int bytes = len <= n ? len-1 : n;
        int ok = lengths[j] == n && buf[0] == '~';
        if (len) ok &= buf[bytes+1] == 0 && !memcmp(full+1, buf+1, (size_t)bytes);
        for (int k = len+1; k <= SPACE+1; ++k) ok &= buf[k] == '~';
        if (ok) mask |= 1 << j;
    }
    printf("C %zu %016" PRIx64 " %d %d %d %d %d %d %d %d", i, s->bits,
           s->mode, n, EDOM, err, before, flags, mask, effects);
    for (int j = 0; j < 6; ++j) printf(" %d", lengths[j]);
    printf(" [%s]\n", full+1);
    return 0;
}

int main(void) {
    const int modes[] = {FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO};
    if (!setlocale(LC_ALL, "C")) return 1;
    printf("ENV %s %s %zu %zu %zu %d %d %d %d %d %d\n", setlocale(LC_NUMERIC, NULL),
           localeconv()->decimal_point, sizeof(int), sizeof(size_t), sizeof(double),
           ERANGE, FE_INEXACT, FE_INVALID, FE_OVERFLOW, FE_UNDERFLOW, FE_DIVBYZERO);
    for (size_t i = 0; i < sizeof rows / sizeof *rows; ++i) {
        int rc = exercise(i, &rows[i], modes[rows[i].mode]);
        if (rc) { fprintf(stderr, "row %zu failed %d\n", i, rc); return rc; }
    }
    for (int m = 0; m < 4; ++m) {
        if (fesetround(modes[m]) || fegetround() != modes[m]) return 20;
        for (size_t i = 0; reads[i] != NULL; ++i) {
            char *end;
            if (feclearexcept(FE_ALL_EXCEPT)) return 21;
            errno = 0;
            double x = strtod(reads[i], &end);
            int e = errno, flags = fetestexcept(FE_ALL_EXCEPT);
            uint64_t bits;
            memcpy(&bits, &x, sizeof bits);
            printf("R %d %zu %016" PRIx64 " %d %d %d %d\n", m, i, bits,
                   (int)(end-reads[i]), e, e == ERANGE, flags);
        }
    }
    if (fesetround(FE_TONEAREST)) return 22;
    char text[80] = "unchanged";
#ifdef CANDIDATE
    if (pve_c_render(text, sizeof text, "%F", 0, 0, 2.5, FE_TONEAREST, ",") != -1
        || strcmp(text, "unchanged")) return 23;
    puts("SYNTHETIC comma declined");
#endif
    int n = FORMAT(text, sizeof text, "%.5Lf", 1.25L);
    printf("LONG %d [%s]\n", n, text);
    const char *choices[] = {"de_DE.UTF-8", "fr_FR.UTF-8", "tr_TR.UTF-8"};
    for (size_t i = 0; i < 3; ++i) {
        const char *selected = setlocale(LC_NUMERIC, choices[i]);
        printf("LOCALE %s %s %s\n", choices[i], selected ? selected : "unavailable",
               localeconv()->decimal_point);
    }
    return fflush(stdout) != 0;
}
