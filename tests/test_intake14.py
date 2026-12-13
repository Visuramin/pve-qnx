"""Closed target links and session object reuse. No QNX access required."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from portlab import intake, linked

TYPE="typedef double (*Fn)(const char *, char **);\n"
CALL=TYPE+"""Fn source(int);
double value(char *s) {
    Fn const read = source(0);
    return read(s,0);
}
int main(void){return value("3")!=3;}
"""
IMPL="#include <stdlib.h>\n"+TYPE+"""Fn source(int n) {
    if(n) return strtod;
    return &strtod;
}
"""


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"),"Linux Clang 17 required")
class Linked(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work=Path(temp.name)
        self.root=self.work/"test project"
        self.root.mkdir()

    def sites(self,source=CALL,impl=IMPL):
        units=[]
        for index,(name,content) in enumerate((("caller.c",source),("impl.c",impl)),1):
            (self.root/name).write_bytes(content.encode())
            unit=intake._inspect(self.root,({"file":name,"directory":".","number":index},
                                 ["-std=c11","-O2"],name),linked=True)
            units.append(unit)
        self.units=units
        return linked.resolve(units,[1,2],"demo")["sites"]

    def test_position_and_reconstruction(self):
        for source in (CALL,"\ufeff/* ö */\n"+CALL.replace("\n","\r\n"),CALL.replace(
                "return read(s,0);","Fn const alias = read;\n    return alias(s,0);")):
            with self.subTest(code=source):
                found=self.sites(source)
                self.assertEqual(len(found),1)
                hit=found[0]
                token=hit["token"]
                raw=source.encode()
                self.assertEqual(raw[hit["offset"]:hit["end"]],token.encode())
                self.assertEqual(hit["provider_edge"]["body_lines"],[3,6])
                self.assertEqual(len(hit["provider_edge"]["origins"]),2)
                edited=linked.trial_bytes(raw,"caller.c",found)
                self.assertIn(b"return pve_exact(s,0);",edited)
                self.assertIn(b"source(0);",edited)
                for stale in (edited,b"!" + raw,raw+b" "):
                    with self.assertRaises(ValueError):
                        linked.trial_bytes(stale,"caller.c",found)
                with self.assertRaises(ValueError):
                    linked.trial_bytes(raw,"caller.c",found*2)
                self.assertEqual((self.root/"caller.c").read_bytes(),raw)

    def test_ambiguous_and_conditional(self):
        custom="static double other(const char *s,char **e){return 1;}\n"
        for name,source,impl in (
            ("split",CALL,custom+IMPL.replace("&strtod","other")),
            ("macro",CALL,"#define VIA strtod\n"+IMPL.replace("&strtod","VIA")),
            ("escaped",CALL.replace("return read","const Fn *p=&read;\n    return read"),IMPL),
            ("missing return",CALL,IMPL.replace("return &strtod;","")),
            ("different signature",CALL,IMPL.replace("int n","long n")),
            ("shadow",CALL,custom+IMPL.replace("if(n) return strtod;","Fn strtod=other;").replace("&strtod","strtod")),
            ("weak",CALL,IMPL.replace("Fn source","__attribute__((weak)) Fn source")),
            ("conditional",CALL,IMPL.replace("return &strtod;","#ifdef NEVER\n    return 0;\n#endif\n    return strtod;")),
            ("producer cast",CALL,IMPL.replace("&strtod","(Fn) strtod")),
            ("mutable",CALL.replace("Fn const","Fn"),IMPL),
            ("old prototype",CALL,IMPL.replace("#include <stdlib.h>","double strtod();")),
            ("callee macro","#define CALL read\n"+CALL.replace("return read(","return CALL("),IMPL)):
            with self.subTest(name=name):
                self.assertEqual(self.sites(source,impl),[])

    def test_bind_only_the_selected_target(self):
        self.sites()
        for order in ([1],[2],[1,2,2]):
            self.assertFalse(linked.resolve(self.units,order,"demo")["sites"])
        bad=dict(self.units[1],number=3,file="other.c")
        self.assertFalse(linked.resolve(self.units+[bad],[1,2,3],"demo")["sites"])
        self.assertEqual(len(linked.resolve(self.units+[bad],[1,2],"demo")["sites"]),1)

    def test_immutable_provider(self):
        base="#include <stdlib.h>\n"+TYPE+"struct Ops{ Fn callback; };\nFn source(int n){"
        for count,body in (
            (1,"const struct Ops ops={strtod};return ops.callback;"),
            (1,"static Fn const table[2]={strtod,&strtod};return table[1];"),
            (1,"Fn const callback=&strtod;return callback;"),
            (0,"Fn table[2]={strtod,strtod};return table[0];"),
            (0,"Fn const table[2]={strtod,0};return table[0];"),
            (0,"Fn const table[2]={strtod};return table[0];"),
            (0,"Fn const table[2]={strtod,strtod};return table[n];"),
            (0,"Fn const table[2]={strtod,strtod};return table[2];"),
            (0,"struct Ops ops={strtod};return ops.callback;"),
            (0,"Fn const callback=strtod;const Fn *copy=&callback;return callback;")):
            with self.subTest(body=body):
                self.assertEqual(len(self.sites(impl=base+body+"}")),count)

    def test_object_identity_and_recovery(self):
        self.sites()
        recipe=self.work/"make.log"
        recipe.write_text("cc -O2 -c caller.c -o a.o\ncc -O2 -c impl.c -o b.o\n"
                          "ar rcs impl.a b.o\ncc a.o impl.a -o app\n")
        parser=argparse.ArgumentParser()
        intake.add_cli(parser.add_subparsers())
        session=intake.InspectionSession()

        def replay(name):
            path=self.work/(name+".json")
            args=parser.parse_args(["import-project","--make-log",str(recipe),"--target","app",
                                    "--root",str(self.root),"--linked","--out",str(path)])
            with contextlib.redirect_stdout(io.StringIO()):
                session.inspect(args)
            return json.loads(path.read_bytes())

        initial=replay("first")
        self.assertEqual(initial["refresh"]["object_builds"],[1,2])
        self.assertEqual(len(initial["linked"]["sites"]),1)
        repeat=replay("repeat")
        self.assertEqual(repeat["refresh"]["object_hits"],[1,2])
        self.assertEqual(repeat["build"],initial["build"])
        (self.root/"caller.c").write_text(CALL+"\n/* revision */")
        self.assertEqual(replay("change")["refresh"]["object_hits"],[2])
        key=next(k for k in session._previous if isinstance(k,tuple))
        session._previous[key]=(b"stale",session._previous[key][1])
        with self.assertRaisesRegex(ValueError,"Cached object"):
            replay("fail")
        self.assertFalse((self.work/"fail.json").exists())
        self.assertEqual(replay("recovered")["refresh"]["object_builds"],[1,2])
