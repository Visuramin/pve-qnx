"""Emit only observed recipes. Runtime fallbacks retain the native call semantics."""
from pathlib import Path
import json
from .model import PAIRS

FORMATS = ["%F","%Y-%m-%d","%D","%m/%d/%y","%R","%H:%M","%T","%H:%M:%S"]
def header(model):
    decl = ["#ifndef PVE_GENERATED_H","#define PVE_GENERATED_H",
            "#include <errno.h>","#include <stddef.h>","#include <string.h>","#include <time.h>",
            "static _Thread_local unsigned pve_review_calls;",
            (Path(__file__).with_name("calendar.inc")).read_text()]
    dispatch=[]
    for idx,fmt in enumerate(FORMATS):
        rule=model["formats"][fmt]
        quote=json.dumps
        name=f"pve_parse_{idx}"
        dispatch.append(f"    if (!strcmp(f,{quote(fmt)})) return {name}(s,f,v);")
        if not (rule["expand"] or rule["calendar"] or rule["rollback"]):
            decl.append(f"#define {name} strptime")
            continue
        allowed=" || ".join(f"!strcmp(s,{quote(s)})" for s in rule["known_rejections"]) or "0"
        commit="" if rule["rollback"] else "*v = trial;"
        calc=" && pve_calendar(&trial)" if rule["calendar"] else ""
        decl.append(f"""static inline char *{name}(const char *s,const char *f,struct tm *v)
{{
    int saved_errno=errno;
    struct tm trial=*v;
    char *end=strptime(s,{quote(rule["backend"])},&trial);
    if (end && pve_canonical(s,(size_t)(end-s),{idx//2}){calc}) {{
        *v=trial;
        return end;
    }}
    if (!end && ({allowed})) {{
        {commit}
        return NULL;
    }}
    ++pve_review_calls;
    errno=saved_errno;
    return strptime(s,f,v);
}}""")
    # The generic dispatcher is used only in the fixed observation harness.
    decl+=["static inline char *pve_observe(const char *s,const char *f,struct tm *v)","{",
           *dispatch,"    ++pve_review_calls; return strptime(s,f,v);","}","#endif"]
    return "\n".join(decl)+"\n"
