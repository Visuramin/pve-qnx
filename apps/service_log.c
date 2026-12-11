#include <stdio.h>
#include <string.h>
#include <time.h>

/* Parse the date prefix, then use the unconsumed device ID for dispatch. */
static void classify(const char *entry)
{
    struct tm fields={0};
    fields.tm_isdst=-1;
    char *id=strptime(entry,"%D",&fields);
    if (!id || *id!='|') {
        printf("reject month=%d\n",fields.tm_mon);
        return;
    }
    printf("%s %s ordinal=%d\n",id+1,
           fields.tm_wday==0 || fields.tm_wday==6 ? "on-call":"depot",fields.tm_yday);
}
int main(void)
{
    const char *records[]={"02/29/24|bus-7","03/02/24|bus-8","12/31/69|archive",
                           "01/01/68|legacy","02/x/24","13/01/24","03/05/15tail"};
    for (size_t i=0;i<sizeof records/sizeof *records;++i) classify(records[i]);
    return 0;
}
