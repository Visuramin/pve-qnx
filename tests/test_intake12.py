"""Regression and negative controls for V12 project intake and local pointer analysis."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from portlab import bindings, intake, project
from portlab.build import ROOT

HOST=sys.platform.startswith("linux") and shutil.which("clang-17")
PRELUDE="""#include <stdlib.h>
typedef double (*F)(const char *,char **);
typedef F Alias;
static double custom(const char *s,char **e){return 4.0;}
"""
USE="return p(s,0);"
READ="const F p=strtod;"
TWICE="return p(s,0) + p(s,0);"


def cases():
    """Positive and negative fixture families named by their binding property."""
    def src(body,prefix="",arg="",start=""):
        return start+PRELUDE+prefix+"\nstatic double parse(const char *s,int n"+arg+"){\n"+body+"\n}\n"
    yield "two uses",2,src(READ+TWICE)
    yield "typedef chain",2,src("Alias const p=strtod;"+TWICE)
    yield "const aliases",2,src(READ+"const F q=p;return q(s,0)+p(s,0);")
    yield "conditional",2,src("const F p=n?strtod:&strtod;"+TWICE)
    yield "if else",2,src("F p;if(n){p=&strtod;}else p=strtod;\n"+TWICE)
    yield "static standard",1,src(READ+USE)
    yield "parentheses",2,src(READ+"return (p)(s,0)+((p))(s,0);")
    yield "encoded",2,"\ufeff"+src("/* ü */"+READ+TWICE).rstrip().replace("\n","\r\n")+" // final"
    yield "side effects",2,src(READ+"double x=p(s+n++,0);\nreturn x+p(s+n++,0);")
    yield "address",0,src(READ+"const F *q=&p;"+TWICE)
    yield "runtime",0,src("const F p=n?strtod:custom;"+TWICE)
    yield "volatile",0,src("F const volatile p=strtod;"+USE)
    yield "parameter",0,src(USE,arg=",F p")
    yield "member",0,src("struct {F p;} a={strtod};return a.p(s,0);")
    yield "table",0,src("F const a[1]={strtod};return a[0](s,0);")
    yield "global",0,src(USE,"static F const p=strtod;")
    yield "macro",0,src(READ+"return CALL(s,0);","#define CALL p")
    yield "shadow",0,src("F strtod=custom;"+READ+USE)
    yield "switch",0,src(READ+"switch(n){case 1:return p(s,0);}"+USE)
    yield "weak",0,src(READ+USE,"extern double strtod(const char*,char**) __attribute__((weak));")
    yield "local strtod",0,src(READ+USE,"double strtod(const char *x,char **e){return 2.0;}")
    yield "inline",0,src("return internal(s);",'#include "inline.h"')
    yield "missing branch",0,src("F p;if(n)p=strtod;"+USE)
    yield "static custom",0,src("const F p=custom;"+USE)
    yield "feature switch",0,src(READ+USE,start="#define _GNU_SOURCE\n")
    yield "reserved",0,src(READ+USE,"static double pve_exact(void){return 0;}")
    yield "external callback",0,src(USE,"extern F const p;")
    yield "producer",0,src("F const p=get();"+USE,"extern F get(void);")
    yield "unevaluated",0,src(READ+"return sizeof(p(s,0));")
    yield "reassigned after branch",0,src("F p;if(n)p=strtod;else p=&strtod;p=custom;"+USE)
    yield "different branch",0,src("F p;if(n)p=strtod;else p=custom;"+USE)


class Intake(unittest.TestCase):
    def setUp(self):
        ctx=tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.tmp=Path(ctx.name).resolve()
        self.root=self.tmp/"src"
        self.root.mkdir()
        (self.root/"x.c").write_text("int main(void){return 0;}\n")
        self.cmd=["clang-17","-std=c11","-O2","-c","x.c","-o","unit.o"]
        self.row=dict(directory=".",file="x.c",arguments=self.cmd)

    def invoke(self,rows,*options):
        (self.tmp/"records.json").write_text(json.dumps(rows))
        parser=argparse.ArgumentParser()
        intake.add_cli(parser.add_subparsers())
        args=parser.parse_args(["import-project","--root",str(self.root),"--database",
                                str(self.tmp/"records.json"),"--out",str(self.tmp/"scan.json"),*options])
        with contextlib.redirect_stdout(io.StringIO()):
            intake.run(args)
        return json.loads((self.tmp/"scan.json").read_text())

    def test_never_execute_recipes(self):
        for cmd in ["cc -c x.c && echo no", "cc -c x.c $(echo x)", "cd sub && cc -c x.c",
                    "cc -c x.c @args","cc -c x.c -Xclang anything","cc -c x.c -funknown"]:
            with self.subTest(cmd=cmd),self.assertRaises(ValueError):
                self.invoke([dict(directory=".",file="x.c",command=cmd)],"--list")
        self.assertFalse((self.tmp/"scan.json").exists())

    def test_absolute_quoted_and_duplicate(self):
        path=self.root/"other name.c"
        path.write_bytes((self.root/"x.c").read_bytes())
        row=dict(directory=str(self.root),file=str(path),command=f'/usr/bin/cc -c "{path.as_posix()}" -o two.o')
        result=self.invoke([row,self.row],"--list")
        self.assertNotIn(str(self.tmp),json.dumps(result))
        self.assertEqual(result["units"][0]["file"],path.name)
        with self.assertRaises(ValueError):
            self.invoke([row],"--list")

    def test_no_link_guess(self):
        with self.assertRaises(ValueError):
            self.invoke([self.row],"--target","app")
        x=intake._compile(self.root,self.root,self.row,1)
        y=intake._compile(self.root,self.root,self.row,2)
        with self.assertRaises(ValueError):
            intake._resolve([x,y],{},{"app":["x.c"]})
        self.assertEqual(intake._resolve([x,y],{},{"app":["row:2"]})[1]["app"],[2])

    def test_path_and_options(self):
        for extra in (["-I",".."],["-o","out.o"],["-include","nowhere.h"],["-U","PVE_X"]):
            with self.subTest(extra=extra),self.assertRaises(ValueError):
                self.invoke([dict(self.row,arguments=self.cmd+extra)],"--list")

    @unittest.skipUnless(HOST,"Linux Clang 17 required")
    def test_selection_free_contract(self):
        links=self.tmp/"link.json"
        links.write_text(json.dumps({"version":1,"targets":{"demo":["unit.o","-lm"]}}))
        contract=self.tmp/"build.json"
        result=self.invoke([self.row],"--target","demo","--link",str(links),"--contract",str(contract))
        self.assertEqual(result["decision"],"HOST_LINKED")
        plan=json.loads(contract.read_text())
        self.assertFalse({"selected","rows"} & plan.keys())
        self.assertEqual(project.configuration(dict(plan,selected={},rows=[]))[0]["path"],"x.c")

    @unittest.skipUnless(HOST,"Linux Clang 17 required")
    def test_pointer_matrix(self):
        (self.root/"inline.h").write_text("static inline double internal(const char*x){return strtod(x,0);}\n")
        for name,count,source in cases():
            with self.subTest(name=name):
                (self.root/"x.c").write_bytes(source.encode())
                report=bindings.analyze(self.root/"x.c")
                self.assertEqual(len(report["eligible"]),count)
                if count:
                    raw=source.encode()
                    trial=project.reconstruct(raw,dict(report,path="x.c",selected=report["eligible"]))
                    self.assertEqual(trial.count(b"pve_exact(")+trial.count(b"pve_exact)"),count)

    @unittest.skipUnless(HOST,"Linux Clang 17 required")
    def test_independent_edits(self):
        folder=self.tmp/"trial"
        folder.mkdir()
        shutil.copy(ROOT/"qualification/exact.h",folder/"exact.h")
        name,count,src=next(cases())
        path=self.root/"x.c"
        path.write_bytes(src.encode())
        report=bindings.analyze(path)
        for index in range(1,count+1):
            dst=folder/"x.c"
            dst.write_bytes(project.reconstruct(src.encode(),dict(report,path="x.c",selected=[index])))
            bindings.check(path,dst,[report["sites"][index-1]])
            dst.write_bytes(dst.read_bytes()+b"\n")
            with self.assertRaises(ValueError):
                bindings.check(path,dst,[report["sites"][index-1]])
