/* MIT. See LICENSE. Define PVE_EXACT_IMPLEMENTATION in exactly one
   translation unit. Ship the matching PVE qualification/exact.h. */
#ifndef PVE_SHARED_EXACT_H
#define PVE_SHARED_EXACT_H
double pve_shared_decimal(const char *text, char **endptr);
#ifdef PVE_EXACT_IMPLEMENTATION
#include "exact.h"
double pve_shared_decimal(const char *text, char **endptr) {
    return pve_exact(text, endptr);
}
#endif
#endif
