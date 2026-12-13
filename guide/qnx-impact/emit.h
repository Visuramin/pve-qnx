/* PVE. Only direct, statically checked "literal prefix%f\n" calls with one
   finite double in C locale. This console demonstration does not observe
   errno or FP flags. No second write, no double evaluation. */
#include <math.h>
#include "fixed.h"
static int pve14_line(const char *format, double value) {
    const char *pct=strchr(format,'%');
    int saved=errno;
    char text[PVE_FIXED_CAPACITY];
    int use=pct && pct-format<=64 && !strcmp(pct,"%f\n") && isfinite(value)
        && !strcmp(localeconv()->decimal_point,".") && pve_fixed(text,value,6,fegetround());
#ifdef PVE14_TRACE
    uint64_t bits;
    memcpy(&bits,&value,8);
    fprintf(stderr,"@output %016" PRIx64 " %d\n",bits,use);
#endif
    errno=saved;
#ifdef PVE14_PASSTHROUGH
    return printf(format,value);
#else
    return use ? printf("%.*s%s\n",(int)(pct-format),format,text) : printf(format,value);
#endif
}
