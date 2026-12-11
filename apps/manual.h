/* Hand-authored comparison algorithm. The experiment sets TZ=UTC0 and LC_ALL=C. */
#include <errno.h>
#include <string.h>
#include <time.h>

static inline char *manual_parse(const char *s, const char *fmt, struct tm *v)
{
    int iso=!strcmp(fmt,"%F"), us=!strcmp(fmt,"%D");
    int transactional=iso || us || !strcmp(fmt,"%T") || !strcmp(fmt,"%R");
    const char *backend=iso?"%Y-%m-%d":us?"%m/%d/%y":
        !strcmp(fmt,"%T")?"%H:%M:%S":!strcmp(fmt,"%R")?"%H:%M":fmt;
    struct tm trial=*v;
    char *end=strptime(s,backend,&trial);
    if (!end) {
        if (!transactional) *v=trial;
        return NULL;
    }
    if (iso || us || !strcmp(fmt,"%Y-%m-%d") || !strcmp(fmt,"%m/%d/%y")) {
        int saved=errno;
        struct tm copy=trial;
        copy.tm_hour=12; copy.tm_min=0; copy.tm_sec=0; copy.tm_isdst=0;
        (void)mktime(&copy);
        trial.tm_wday=copy.tm_wday; trial.tm_yday=copy.tm_yday;
        errno=saved;
    }
    *v=trial;
    return end;
}
static inline size_t manual_render(char *s,size_t n,const char *fmt,const struct tm *v)
{
    return strftime(s,n,!strcmp(fmt,"%F")?"%Y-%m-%d":!strcmp(fmt,"%T")?"%H:%M:%S":fmt,v);
}
