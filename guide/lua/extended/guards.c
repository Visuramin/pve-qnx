/* Helper boundary and inventory of unmodified C library behavior. */
#include "lua_decimal_format.h"
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>

static int evaluated;
static double operand(void) { ++evaluated; return 2.5; }

int main(void) {
    char out[420]="untouched", shortbuf[9];
    const int modes[]={FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO,FE_TONEAREST};
    for (int i=0;i<4;i++) {
        if (fesetround(modes[i]) || fegetround()!=modes[i]) return 1;
        int flags=fetestexcept(FE_ALL_EXCEPT);
        errno=ERANGE;
        int length=pve_format_decimal(out,sizeof out,"%+.0f",operand());
        if (errno!=ERANGE || fegetround()!=modes[i] || flags!=fetestexcept(FE_ALL_EXCEPT)
            || evaluated!=i+1) return 2;
        if (i<3 && (length!=-1 || strcmp(out,"untouched"))) return 3;
        if (i==3 && (length!=2 || strcmp(out,"+2"))) return 4;
    }
    if (pve_format_try(out,sizeof out,"%+f",2.5,FE_TONEAREST,",")!=-1 || strcmp(out,"+2")) return 5;
    const char *outside[]={"%F","%*f","%.*g","%a","%A","%100f","%.100f","%Lf","%fX","%"};
    for (size_t i=0;i<sizeof outside/sizeof *outside;i++)
        if (pve_format_decimal(out,sizeof out,outside[i],2.5)!=-1 || strcmp(out,"+2")) return 6;
    if (pve_format_decimal(NULL,0,"%f",2.5)!=-1) return 7;
    memset(shortbuf,'X',sizeof shortbuf);
    const char *spec="%+07.2f";
    if (pve_format_decimal(shortbuf,7,spec,2.5)!=-1 || memcmp(shortbuf,"XXXXXXXXX",9)) return 8;
    if (pve_format_decimal(shortbuf,8,spec,2.5)!=7 || memcmp(shortbuf,"+002.50\0X",9)) return 9;
    puts("PASS modes=4 fallback=3 synthetic_comma=1 helper_capacity=3 flags_unchanged=4 errno=4 eval=4");

    /* These are C controls. Lua rejects stars and uppercase F before dispatch. */
    volatile int three=3;
    int zero=snprintf(NULL,0,"%*.*f",7,2,1.5);
    memset(shortbuf,'X',sizeof shortbuf);
    int trunc=snprintf(shortbuf,(size_t)three,"%*.*f",7,2,1.5);
    if (zero!=7 || trunc!=7 || memcmp(shortbuf,"  \0X",4)) return 10;
    int full=snprintf(shortbuf,8,"%*.*f",7,2,1.5);
    if (full!=7 || memcmp(shortbuf,"   1.50\0X",9)) return 11;
    int upper=snprintf(out,sizeof out,"%F",1.5);
    printf("C sizes=%d,%d,%d upper=%d [%s]\n",zero,trunc,full,upper,out);
    int n=printf("C printf [%*.*f]\n",7,2,1.5);
    if (n!=19) return 12;
    printf("C printf bytes=%d\n",n);
    const char *families[]={"%+f","%F","%.17e","%.17E","%.17g","%.17G","%a","%A"};
    const uint64_t samples[]={UINT64_C(0x44a52d02c7e14af6),UINT64_C(0x4340000000000000)};
    for (int w=0;w<2;w++) {
        double sample;
        memcpy(&sample,&samples[w],sizeof sample);
        for (size_t k=0;k<sizeof families/sizeof *families;k++) {
            int size=snprintf(out,sizeof out,families[k],sample);
            if (size<0 || (size_t)size>=sizeof out || strlen(out)!=(size_t)size) return 13;
            printf("C sample %016" PRIx64 " %s %d [%s]\n",samples[w],families[k],size,out);
        }
    }

    /* errno, end position and floating exceptions belong to this separate
       libc strtod experiment. The format adapter never reparses its value. */
    const char *texts[]={"1e999x","-1e-999x","1e+x","-0.0x","abc","1.25x"};
    for (int i=0;i<6;i++) {
        char *end;
        feclearexcept(FE_ALL_EXCEPT);
        errno=0;
        double x=strtod(texts[i],&end);
        int saved=errno;
        int flags=fetestexcept(FE_ALL_EXCEPT);
        uint64_t word;
        memcpy(&word,&x,sizeof word);
        printf("C strtod %d %016" PRIx64 " consumed=%d errno=%d range=%d flags=%x\n",
               i,word,(int)(end-texts[i]),saved,saved==ERANGE,flags);
    }
    return fflush(stdout)!=0;
}
