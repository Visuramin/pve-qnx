#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
static unsigned long long bits(double x) {
    uint64_t z;
    memcpy(&z, &x, sizeof z);
    return (unsigned long long)z;
}
int main(void) {
    char line[2052], *a, *b;
    if (!fgets(line, sizeof line, stdin)) return 3;
    double first=strtod(line,&a);
    if(a==line || *a!=',') goto invalid;
    double second=strtod(a+1,&b);
    if(b==a+1 || *b!='\n') goto invalid;
    printf("%016llx,%016llx\n",bits(first),bits(second));
    return 0;
invalid:
    fputs("invalid pair\n",stderr);
    return 2;
}
