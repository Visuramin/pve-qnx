#ifndef PVE_WIRE_H
#define PVE_WIRE_H
#include <stdint.h>
#define PVE_BATCH 16
struct pve_value { uint64_t bits; uint32_t valid; uint32_t reserved; };
struct pve_frame {
    uint32_t start;
    uint32_t count;
    struct pve_value values[PVE_BATCH];
};
#endif
