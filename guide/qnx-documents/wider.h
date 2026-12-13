/* MIT. Comparison-only strategy. A wider parse can still double round.
 * This diagnostic header is never included in approved sources. */
#ifndef PVE_EXPERIMENT_WIDER_H
#define PVE_EXPERIMENT_WIDER_H
#include <stdlib.h>
#include <fenv.h>
#include <errno.h>
#include <locale.h>
#include <string.h>
static inline double pve_exact(const char *s, char **endptr) {
    char *end;
    double initial=strtod(s,&end);
    if (endptr) *endptr=end;
    int saved=errno;
    fenv_t state;
    if (fegetenv(&state)!=0) abort();
    if (fegetround()==FE_TONEAREST && !strcmp(localeconv()->decimal_point,".")) {
        char *last;
        long double wider=strtold(s,&last);
        if (last==end) initial=(double)wider;
    }
    if (fesetenv(&state)!=0) abort();
    errno=saved;
    return initial;
}
#endif
