#include <stdlib.h>
#include "router.h"

Reader provider(int row) {
    if (row) return &strtod;
    return strtod;
}
