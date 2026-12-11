#include <stdio.h>
#include <string.h>
int main(void)
{
    const size_t cap[]={0,4,12};
    for (int f=0;f<2;++f) for (int j=0;j<3;++j) {
        unsigned char b[16];
        memset(b,0x7e,sizeof b);
        int n=f ? snprintf((char *)b,cap[j],"%04u",17u) :
                  snprintf((char *)b,cap[j],"%s:%u","AX",17u);
        printf("%d %zu %d ",f,cap[j],n);
        for (size_t k=0;k<sizeof b;++k) printf("%02x",(unsigned)b[k]);
        puts("");
    }
    return fflush(stdout)==EOF;
}
