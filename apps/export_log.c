#include <stdio.h>
#include <time.h>

static void export_event(const char *record)
{
    struct tm t={0};
    char date[40], clock[40];
    char *tail=strptime(record,"%F",&t);
    if (!tail || *tail!='|') { puts("rejected"); return; }
    size_t a=strftime(date,sizeof date,"%F",&t);
    size_t b=strftime(clock,sizeof clock,"%H:%M:%S",&t);
    if (!a || !b) { puts("format-failed"); return; }
    printf("%s %s weekday=%d event=%s\n",date,clock,t.tm_wday,tail+1);
}
int main(void)
{
    export_event("2024-02-29|inspection");
    export_event("2015-03-05|restart");
    export_event("2000-01-01|inventory");
    export_event("2024-13-01");
    return 0;
}
