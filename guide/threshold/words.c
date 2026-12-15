/* MIT. A separate client of the same implementation, not an edit in the REPL. */
#include "tinyexpr.h"
#include <stdio.h>
#include <inttypes.h>
#include <string.h>
#include <fenv.h>

int main(void) {
    if (fegetround() != FE_TONEAREST || sizeof(double) != 8) return 2;
    char line[160];
    while (fgets(line, sizeof line, stdin)) {
        int err = 0;
        char *nl = strchr(line, '\n');
        if (!nl) return 3;
        *nl = 0;
        double d = te_interp(line, &err);
        uint64_t u;
        memcpy(&u, &d, 8);
        if (err) printf("ERR %d\n", err);
        else printf("%016" PRIx64 "\n", u);
    }
    return ferror(stdin) || fflush(stdout) != 0;
}
