#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
extern double channel0(const char *);
extern double channel1(const char *);
extern double channel2(const char *);
extern double channel3(const char *);
extern double channel4(const char *);
extern double channel5(const char *);
static uint64_t bits(double value) {
    uint64_t b;
    memcpy(&b,&value,sizeof b);
    return b;
}
int main(void) {
    char line[512];
    if (!fgets(line,sizeof line,stdin)) return 2;
    char *p = strchr(line,'|');
    if (!p) return 3;
    *p++ = 0;
    uint64_t stored = strtoull(p,NULL,16);
    int ok = 1;
    ok &= channel0("1.5") == 1.5;
    ok &= bits(channel1(line)) == stored;
    ok &= bits(channel2(line)) == bits((atof)(line));
    ok &= bits(channel3(line)) == stored;
    ok &= bits(channel4(line)) == stored;
    ok &= channel5("1.5") == 1.5;
    puts(ok ? "OK" : "DIFF");
    return 0;
}
