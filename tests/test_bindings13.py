"""Keep source labels fixed. Offers are analysis decisions, never target approvals."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from portlab import bindings, project
from portlab.build import ROOT

HEADER = """#include <stdlib.h>
typedef double (*Reader)(const char *, char **);
static double custom(const char *s, char **e){return 0.0;}
"""
BASE = "static Reader source(int n){return strtod;}\n"
CALL = """double parse(const char *s, int n){
 Reader const convert=source(n);
 return convert(s,0);
}
"""


def examples():
    yield "one producer", 1, HEADER+BASE+CALL
    yield "address", 1, HEADER+BASE.replace("strtod", "&strtod")+CALL
    yield "diamond", 1, HEADER+BASE.replace("return strtod;", "if(n)return strtod;else return &strtod;")+CALL
    yield "early return", 1, HEADER+BASE.replace("return strtod;", "if(n)return strtod;return &strtod;")+CALL
    yield "ternary", 1, HEADER+BASE.replace("strtod", "n?&strtod:strtod")+CALL
    yield "two callers", 2, HEADER+BASE+CALL+CALL.replace("parse","other")
    yield "factory alias", 2, HEADER+BASE+CALL.replace("return convert(s,0);",
        "Reader const next=convert;\n return next(s,0)+convert(s,0);")
    yield "factory effects", 1, HEADER+BASE+CALL.replace("source(n)", "source(n++)")
    yield "forwarder", 1, HEADER+BASE.replace("source", "first")+BASE.replace("strtod", "first(n)")+CALL
    yield "same line", 2, HEADER+BASE+CALL.replace("convert(s,0)", "convert(s,0)+(convert)(s,0)")
    yield "producer with BOM", 1, "\ufeff"+(HEADER+"/* ölçüm */\n"+BASE+CALL).rstrip().replace("\n","\r\n")
    yield "unrelated conversion", 1, HEADER+BASE.replace("strtod", "custom")+CALL.replace("convert(s,0)", "convert(s,0)+strtod(s,0)")
    yield "inactive preprocessing", 1, HEADER+"#if 0\n"+BASE.replace("strtod","custom")+"#endif\n"+BASE+CALL
    yield "unresolved external", 0, HEADER+"extern Reader source(int);\n"+CALL
    yield "external body", 0, HEADER+BASE.replace("static ","")+CALL
    yield "forward prototype", 0, HEADER+"static Reader source(int);\n"+CALL+BASE
    yield "mutable pointer", 0, HEADER+BASE+CALL.replace(" const convert"," convert")
    yield "multiple targets", 0, HEADER+BASE.replace("strtod", "n?strtod:custom")+CALL
    yield "missing return", 0, HEADER+BASE.replace("return", "if(n)return")+CALL
    yield "recursive return", 0, HEADER+BASE.replace("strtod", "n?source(n-1):strtod")+CALL
    yield "producer macro", 0, HEADER+"#define GET strtod\n"+BASE.replace("strtod", "GET")+CALL
    yield "caller macro", 0, HEADER+BASE+"#define GET source\n"+CALL.replace("source", "GET")
    yield "producer splice", 0, HEADER+BASE.replace("strtod","strt\\\nod")+CALL
    yield "callback escape", 0, HEADER+BASE+CALL.replace("return convert","Reader const *x=&convert; return convert")
    yield "explicit cast", 0, HEADER+BASE.replace("strtod","(Reader)strtod")+CALL
    yield "hidden branch", 0, HEADER+BASE.replace("return strtod;", "\n#ifdef MASK\nreturn custom;\n#endif\nreturn strtod;")+CALL
    yield "producer shadow", 0, HEADER+BASE.replace("return strtod;", "Reader strtod=custom;return strtod;")+CALL
    yield "volatile", 0, HEADER+BASE+CALL.replace("const convert","const volatile convert")
    yield "reserved helper", 0, HEADER+"int pve_exact;\n"+BASE+CALL
    yield "weak", 0, HEADER+"#pragma weak strtod\n"+BASE+CALL
    yield "direct unprototyped", 0, "double strtod();double x(char*s){return strtod(s,0);}"
    yield "direct vararg", 0, "double strtod(const char*,...);double x(char*s){return strtod(s,0);}"
    yield "direct explicit conversion", 0, HEADER+"double x(char*s){return ((Reader)strtod)(s,0);}"
    yield "direct symbol substitution", 0, HEADER+'extern double strtod(const char*,char**) __asm__("custom");\ndouble x(char*s){return strtod(s,0);}'
    yield "member", 0, HEADER+BASE+CALL.replace("Reader const convert=source(n);",
        "const struct {Reader read;} obj={source(n)};").replace("convert(s,0)", "obj.read(s,0)")
    yield "mutable table", 0, HEADER+BASE+CALL.replace("Reader const convert=source(n);",
        "Reader a[2]={source(n),custom};").replace("convert(s,0)", "a[n&1](s,0)")


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"),"Linux Clang 17 required")
class Producers(unittest.TestCase):
    def test_producer_matrix(self):
        with tempfile.TemporaryDirectory() as d:
            x=Path(d)/"x.c"
            stage=Path(d)/"trial"
            stage.mkdir()
            shutil.copy(ROOT/"qualification/exact.h",stage)
            for name,count,source in examples():
                with self.subTest(name=name):
                    x.write_bytes(source.encode())
                    result=bindings.analyze(x)
                    self.assertEqual(len(result["eligible"]),count)
                    if count:
                        chosen=[result["sites"][i-1] for i in result["eligible"]]
                        trial=stage/"x.c"
                        trial.write_bytes(project.reconstruct(x.read_bytes(),
                            dict(result,path=x.name,selected=result["eligible"])))
                        bindings.check(x,trial,chosen)
                        with self.assertRaisesRegex(ValueError, "#line"):
                            bindings.analyze(trial)
                        self.assertEqual(x.read_bytes(),source.encode())

    def test_target_active_branch(self):
        unit={"path":"x.c","sites":[{"decision":"TRIAL","binding_chain":[
            {"flow":"static-return","body_lines":[3,6]}]}]}
        host={("x.c",3):"static Reader provider(void){",("x.c",5):"return strtod;",("x.c",6):"}"}
        self.assertTrue(bindings.same_producers(unit,host,host))
        self.assertFalse(bindings.same_producers(unit,host,{**host,("x.c",4):"return custom;"}))
