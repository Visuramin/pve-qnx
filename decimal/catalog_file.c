/* Read the unmodified USGS response through each upstream project's public API. */
#include <inttypes.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#ifdef USE_CJSON
#include "cJSON.h"
typedef cJSON node;
static node *field(node *v,const char *s){return cJSON_GetObjectItemCaseSensitive(v,s);}
static node *at(node *v,size_t i){return cJSON_GetArrayItem(v,(int)i);}
static size_t length(node *v){return (size_t)cJSON_GetArraySize(v);}
static const char *text_value(node *v){return cJSON_GetStringValue(v);}
static int numeric(node *v){return cJSON_IsNumber(v);}
static double value(node *v){return cJSON_GetNumberValue(v);}
#else
#include "parson.h"
typedef JSON_Value node;
static node *field(node *v,const char *s){return json_object_get_value(json_value_get_object(v),s);}
static node *at(node *v,size_t i){return json_array_get_value(json_value_get_array(v),i);}
static size_t length(node *v){return json_array_get_count(json_value_get_array(v));}
static const char *text_value(node *v){return json_value_get_string(v);}
static int numeric(node *v){return json_value_get_type(v)==JSONNumber;}
static double value(node *v){return json_value_get_number(v);}
#endif
int read_catalog(void)
{
    char document[32768];
    FILE *f=fopen("catalog","rb");
    if (!f) return 2;
    size_t n=fread(document,1,sizeof document,f);
    int bad=ferror(f) || n==sizeof document;
    fclose(f);
    if (bad) return 2;
    document[n]='\0';
#ifdef USE_CJSON
    node *root=cJSON_ParseWithOpts(document,NULL,1);
#else
    node *root=json_parse_string(document);
#endif
    if (!root) return 2;
    node *events=field(root,"features");
    int status=length(events)==32?0:2;
    for (size_t i=0;!status && i<length(events);++i) {
        node *event=at(events,i),*coords=field(field(event,"geometry"),"coordinates");
        const char *id=text_value(field(event,"id"));
        if (!id || length(coords)!=3) {status=2;break;}
        for (int j=0;j<4;++j) {
            node *v=j==3?field(field(event,"properties"),"mag"):at(coords,(size_t)j);
            if (!numeric(v)) {status=2;break;}
            double number=value(v);uint64_t bits;memcpy(&bits,&number,sizeof bits);
            printf("%s %d %016" PRIx64 "\n",id,j,bits);
        }
    }
#ifdef USE_CJSON
    cJSON_Delete(root);
#else
    json_value_free(root);
#endif
    return status;
}
