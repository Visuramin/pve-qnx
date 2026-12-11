#include "toml.h"
#include "config_inputs.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    for(unsigned i=0;i<sizeof values/sizeof *values;i++){
        char doc[240],err[160];
        snprintf(doc,sizeof doc,"[replay]\nreference = %s\nlabel = \"portability\"\n",values[i]);
        toml_table_t *tree=toml_parse(doc,err,sizeof err);
        if(!tree)return 2;
        toml_table_t *t=toml_table_in(tree,"replay");
        if(!t)return 3;
        toml_datum_t n=toml_double_in(t,"reference");
        uint64_t w=0;
        if(n.ok)memcpy(&w,&n.u.d,8);
        printf("%u %d %016" PRIx64 "\n",i,n.ok,w);
        toml_free(tree);
    }
    return 0;
}
