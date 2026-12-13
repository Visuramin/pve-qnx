/* Reviewed Lua 5.4.8 item path, after checkformat and addlenmod. */
#ifndef PVE_LUA_FIXED_H
#define PVE_LUA_FIXED_H
#include "fixed.h"

/* A negative result leaves the destination untouched for Lua's native call. */
static int pve_lua_try(char *out, size_t capacity, const char *form, double n,
                       int mode, const char *radix)
{
    unsigned precision = 6;
    if (mode != FE_TONEAREST || !radix || strcmp(radix, ".") || *form++ != '%')
        return -1;
    if (*form == '.') {
        ++form;
        if (*form < '0' || *form > '9') return -1;
        precision = (unsigned)(*form++ - '0');
        if (precision == 1 && *form >= '0' && *form <= '8')
            precision = 10u + (unsigned)(*form++ - '0');
    }
    if (strcmp(form, "f")) return -1;
    uint64_t bits;
    memcpy(&bits, &n, sizeof bits);
    if (((bits >> 52) & 2047u) == 2047u) return -1;
    char text[PVE_FIXED_CAPACITY];
    if (!pve_fixed(text, n, precision, mode)) return -1;
    size_t length = strlen(text);
    if (length >= capacity) return -1;
    memcpy(out, text, length + 1);
    return (int)length;
}

static int pve_lua_fixed(char *out, size_t capacity, const char *form, double n)
{
    int saved = errno;
    int result = pve_lua_try(out, capacity, form, n, fegetround(),
                             localeconv()->decimal_point);
    errno = saved;
    return result;
}
#endif
