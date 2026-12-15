/* MIT. Inspect the result of te_interp separately from the original REPL. */
#include "tinyexpr.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <fenv.h>
#include <errno.h>
#include <unistd.h>

int main(void) {
    char line[1024];
    if (fegetround() != FE_TONEAREST || sizeof(double) != 8) return 2;
    printf("PID %ld\n", (long)getpid());
    unsigned index = 0;
    while (fgets(line, sizeof line, stdin)) {
        char *nl = strchr(line, '\n');
        if (!nl || nl[1]) return 3;
        *nl = 0;
        int err = 0;
        if (feclearexcept(FE_ALL_EXCEPT)) return 4;
        errno = 0;
        double value = te_interp(line, &err);
        int saved = errno, flags = fetestexcept(FE_ALL_EXCEPT);
        uint64_t bits;
        memcpy(&bits, &value, sizeof bits);
        if (fegetround() != FE_TONEAREST) return 5;
        printf("%u %d %016" PRIx64 " %d %d\n", index++, err, bits, saved, flags);
    }
    return !index || ferror(stdin) || fflush(stdout) != 0;
}
