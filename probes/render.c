#include <locale.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
int main(void)
{
    const char *formats[] = {"%F", "%Y-%m-%d", "%T", "%H:%M:%S"};
    const struct tm dates[] = {
        {.tm_year=124,.tm_mon=1,.tm_mday=29,.tm_hour=23,.tm_min=7,.tm_sec=4},
        {.tm_year=69,.tm_mon=11,.tm_mday=31,.tm_hour=0,.tm_min=0,.tm_sec=0},
        {.tm_year=168,.tm_mon=0,.tm_mday=1,.tm_hour=8,.tm_min=2,.tm_sec=6}
    };
    if (!setlocale(LC_ALL,"C")) return 2;
    for (int i=0; i<4; ++i)
        for (int j=0; j<3; ++j) {
            char buf[64] = {0};
            size_t n=strftime(buf,j==2 ? 4 : sizeof buf,formats[i],&dates[j]);
            printf("%d|%d|%zu|%s\n",i,j,n,n ? buf : "-");
        }
    return fflush(stdout)==EOF;
}
