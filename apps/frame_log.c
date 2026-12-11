#include <stdio.h>
/* The transmitter drops a truncated identifier instead of sending an ambiguous key. */
static void packet(const char *station,unsigned channel,size_t capacity)
{
    char key[16]={0};
    if (capacity>sizeof key) return;
    int n=snprintf(key,capacity,"%s:%u",station,channel);
    if (n<0 || (size_t)n>=capacity) { printf("drop required=%d\n",n); return; }
    printf("send %s\n",key);
}
int main(void)
{
    packet("AX",17,0); packet("AX",17,4); packet("AX",17,6);
    packet("B",0,4); packet("CELL",256,7); packet("CELL",256,12);
    return 0;
}
