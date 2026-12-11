#include <stdio.h>
#include <time.h>

/* A rejected time edit must leave the previous schedule available for diagnostics. */
static void revise(const char *start, const char *stop)
{
    struct tm a={.tm_hour=7,.tm_min=45}, b={.tm_hour=17,.tm_min=30};
    char *p=strptime(start,"%R",&a);
    char *q=strptime(stop,"%T",&b);
    printf("%s %s start=%02d:%02d stop=%02d:%02d:%02d\n",
           p && !*p ? "start-ok":"start-reject", q && !*q ? "stop-ok":"stop-reject",
           a.tm_hour,a.tm_min,b.tm_hour,b.tm_min,b.tm_sec);
}
int main(void)
{
    revise("09:x","09:03:x");
    revise("06:30","18:45:20");
    revise("24:00","24:00:00");
    revise("x","x");
    return 0;
}
