/* Exercise paths the unmodified generic Lua CLI cannot select directly. */
#include "lua_fixed.h"

int main(void)
{
    char buf[16] = "unchanged";
    const char *native[] = {"%F", "%.f", "%.06f", "%.19f", "%.99f", "%+f",
                            "% 12.6f", "%-10f", "%0f", "%#f", "%e", "%E",
                            "%g", "%G", "%a", "%A", "%lf", "%*f", "%fX", "%"};
    for (size_t i = 0; i < sizeof native / sizeof native[0]; ++i)
        if (pve_lua_fixed(buf, sizeof buf, native[i], 1.0) >= 0) return 1;
    const int modes[] = {FE_TOWARDZERO, FE_DOWNWARD, FE_UPWARD};
    for (size_t i = 0; i < sizeof modes / sizeof modes[0]; ++i) {
        if (fesetround(modes[i]) || fegetround() != modes[i]) return 2;
        if (pve_lua_fixed(buf, sizeof buf, "%f", 2.5) >= 0) return 3;
    }
    if (fesetround(FE_TONEAREST)) return 4;
    if (pve_lua_try(buf, sizeof buf, "%f", 2.5, FE_TONEAREST, ",") >= 0) return 5;
    if (pve_lua_fixed(buf, 0, "%f", 2.5) >= 0 ||
        pve_lua_fixed(buf, 8, "%f", 2.5) >= 0 || strcmp(buf, "unchanged")) return 6;
    errno = ERANGE;
    if (pve_lua_fixed(buf, 9, "%f", 2.5) != 8 || errno != ERANGE ||
        strcmp(buf, "2.500000")) return 7;
    if (pve_lua_fixed(buf, sizeof buf, "%.0f", -2.5) != 2 || strcmp(buf, "-2")) return 8;
    puts("PASS forms=20 directed=3 synthetic_radix=1 capacity=3 errno=1 tie=1");
    return 0;
}
