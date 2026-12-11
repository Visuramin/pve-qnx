#include "tomlc17.h"
#include "modern_inputs.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    for(unsigned i=0;i<sizeof values/sizeof *values;i++){
        char doc[240];int len=snprintf(doc,sizeof doc,"[replay]\nreference = %s\n",values[i]);
        if(len<0 || (size_t)len>=sizeof doc)return 2;
        toml_result_t r=toml_parse(doc,len);if(!r.ok)return 3;
        toml_datum_t n=toml_seek(r.toptab,"replay.reference");
        uint64_t w=0;if(n.type==TOML_FP64)memcpy(&w,&n.u.fp64,8);
        printf("%u %d %016" PRIx64 "\n",i,n.type==TOML_FP64,w);toml_free(r);
    }
    return 0;
}
