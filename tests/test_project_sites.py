"""Project-level source decisions and host-only transformation invariants."""
import codecs
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from portlab.project_sites import analyze, preview

BASE = """#include <stdlib.h>
typedef double (*Read)(const char *, char **);
typedef Read ReadAgain;
double other(const char *, char **);
"""
ALIAS = "double (*const read_number)(const char *, char **) = strtod;"
CALL = "return read_number(text, end);"


def function(body, args="", before=""):
    return BASE + before + "\ndouble read_field(const char *text, char **end" + args + ") {\n" + body + "\n}\n"


# Expected count covers editable call tokens. Explicit pointer initializers
# and calls from local headers are never independent transformation targets.
POSITIVE = {
    "direct": (1, function("return strtod(text, end);")),
    "parenthesized": (1, function("return (strtod)(text, end);")),
    "nested": (2, function('return strtod(strtod(text, 0) ? "1" : "0", end);')),
    "pointer": (1, function(ALIAS + CALL)),
    "const_chain": (1, function("Read const a=strtod; const Read b=a; Read const read_number=b;" + CALL)),
    "typedef_pointer": (1, function("ReadAgain const read_number = strtod; return (read_number)(text, end);")),
    "address_init": (1, function("Read const read_number=(&strtod);" + CALL)),
    "mixed": (2, function(ALIAS + 'return strtod(text,end)+read_number("1.5",0);')),
}

NEGATIVE = {
    "dynamic_select": function("Read const read_number = *text ? strtod : other;" + CALL),
    "reassigned": function("Read read_number=strtod; if (*text) read_number=other;" + CALL),
    "escaping": function("Read const read_number=strtod; save(&read_number);" + CALL,
                         before="void save(Read const *);"),
    "volatile": function("Read const volatile read_number=strtod;" + CALL),
    "macro_init": function("Read const read_number=SOURCE;" + CALL, before="#define SOURCE strtod"),
    "macro_call": function(ALIAS + "return PARSE(text,end);", before="#define PARSE(x,y) read_number(x,y)"),
    "callback": function(CALL, ", Read read_number"),
    "member": function("return config.read_number(text,end);", ", struct Config config",
                       "struct Config { Read read_number; };"),
    "table": function("return table[*text == '-'](text,end);", ", Read *table"),
    "unknown_external": function(CALL, before="extern Read const read_number;"),
    "weak": function(ALIAS + CALL, before="#pragma weak strtod"),
    "goto": function("if (*text) goto use;\n" + ALIAS + "\nuse: " + CALL),
    "switch": function("switch(*text){case '0':return 0;}\n" + ALIAS + CALL),
    "shadow": function("return strtod(text,end);", ", Read strtod"),
    "other_target": function("Read const read_number = other;" + CALL),
    "same_token_different_target": function(ALIAS + "{ Read const read_number=other;" + CALL + "}"),
    "unused_branch": function(ALIAS + "if(!1) " + CALL + " return 0;"),
    "feature_switch": "#define _GNU_SOURCE 1\n" + function(ALIAS + CALL),
    "helper_collision": function(ALIAS + CALL, before="extern int pve_digit(char);"),
    "unsuitable_signature": "extern double strtod(char *, ...); double f(char *s){return strtod(s,0);}",
    "uninitialized": function("Read const read_number;" + CALL),
}


@unittest.skipUnless(shutil.which("clang-17"), "Clang 17 required for project source trials")
class ProjectSites(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "unit.c"
        self.out = self.root / "trial"

    def test_eligible_sites_and_exact_transformed_bytes(self):
        for name, (count, source) in POSITIVE.items():
            with self.subTest(name=name):
                raw = source.encode()
                self.source.write_bytes(raw)
                report = preview(self.source, self.root / name)
                self.assertEqual(len(report["eligible"]), count)
                self.assertEqual(report["target"], "UNMEASURED")
                self.assertEqual(self.source.read_bytes(), raw)
                for site in reversed(report["sites"]):
                    self.assertEqual(site["targets"], ["strtod"])
                    start, end = site["offset"], site["end"]
                    self.assertEqual(raw[start:end].decode(), site["token"])
                    self.assertEqual(site["column"], start - raw.rfind(b"\n", 0, start))
                    if site["kind"] == "indirect":
                        self.assertEqual(site["token"], "read_number")
                        self.assertEqual(site["binding_chain"][-1]["initializer"], "strtod")
                    raw = raw[:start] + b"pve_exact" + raw[end:]
                self.assertTrue((self.root / name / "adapted.c").read_bytes().endswith(raw))

    def test_unproven_calls_cannot_export(self):
        for name, source in NEGATIVE.items():
            with self.subTest(name=name):
                self.source.write_text(source)
                inspection = analyze(self.source)
                self.assertEqual(inspection["decision"], "REVIEW", inspection)
                self.assertEqual(inspection["eligible"], [])
                self.assertTrue(inspection["sites"], inspection)
                self.assertTrue(all(s["reason"] and not s["targets"] for s in inspection["sites"]))
                with self.assertRaises(ValueError):
                    preview(self.source, self.out)
                self.assertFalse(self.out.exists())

    def test_selected_ids_and_single_use(self):
        self.source.write_text(function(ALIAS + "return read_number(text,end)+read_number(text,end);"))
        self.assertEqual(analyze(self.source)["eligible"], [])
        self.source.write_text(POSITIVE["mixed"][1])
        for selected in ([], [True], [1, 1], [0], [3]):
            with self.assertRaises(ValueError):
                preview(self.source, self.out, selected=selected)
        report = preview(self.source, self.out, selected=[2])
        self.assertEqual(report["selected"], [2])
        self.assertIn('strtod(text,end)+pve_exact("1.5",0)', (self.out / "adapted.c").read_text())
        with self.assertRaises(ValueError):
            preview(self.out / "adapted.c", self.root / "again")
        with self.assertRaises(ValueError):
            preview(self.source, self.out)

    def test_conditional_bindings_stable_receipts_and_encoding(self):
        src = function("/* Δ */\nRead const read_number =\n#ifdef CHOOSE\nstrtod;\n#else\nother;\n#endif\n" + CALL)
        raw = codecs.BOM_UTF8 + src.strip().replace("\n", "\r\n").encode()
        self.source.write_bytes(raw)
        self.assertEqual(analyze(self.source)["eligible"], [])
        a = analyze(self.source, defines=["CHOOSE"])
        b = preview(self.source, self.out, defines=["CHOOSE"])
        self.assertEqual(a["sites"], b["sites"])
        self.assertEqual(a["eligible"], [1])
        output = (self.out / "adapted.c").read_bytes()
        self.assertTrue(output.startswith(codecs.BOM_UTF8))
        self.assertTrue(output.endswith(raw[3:].replace(b"return read_number", b"return pve_exact")))
        self.assertIn(b"No newline at end of file", (self.out / "source.patch").read_bytes())

    def test_header_calls_and_feature_macros(self):
        header = self.root / "local.h"
        header.write_text("static inline double aux(char *s){return strtod(s,0);}\n")
        original = header.read_bytes()
        self.source.write_text('#include <stdlib.h>\n#include "local.h"\ndouble f(char *s){return aux(s);}')
        info = analyze(self.source)
        self.assertEqual(info["eligible"], [])
        self.assertEqual(len(info["header_references"]), 1)
        self.source.write_text(function(ALIAS + CALL, before='#include "local.h"'))
        preview(self.source, self.out)
        self.assertEqual(header.read_bytes(), original)
        header.write_text("#define _GNU_SOURCE 1\n")
        self.source.write_text('#include "local.h"\n' + function(ALIAS + CALL))
        self.assertEqual(analyze(self.source)["eligible"], [])

    def test_cross_unit_effects_endptr_errno_and_location(self):
        header = self.root / "reader.h"
        header.write_text("double read_field(const char *, char **);\n")
        self.source.write_text(function(ALIAS + """
    errno=0;
    double value=read_number(once(text),end);
    printf("%s %d %d %d %ld ",__FILE__,__LINE__,calls,errno,(long)(*end-text));
    return value;
    """, before='''#include <errno.h>
#include <stdio.h>
#include "reader.h"
static int calls;
static const char *once(const char *s){++calls;return s;}'''))
        other = self.root / "main.c"
        other.write_text('''#include <stdio.h>
#include "reader.h"
static int once(void){return 1;}
int main(void){char *end; double n=read_field("1.25mm",&end);printf("%.2f %s %d\\n",n,end,once());}
''')
        before = {p: p.read_bytes() for p in (header, other, self.source)}
        self.assertEqual(analyze(other)["sites"], [])
        report = preview(self.source, self.out)
        self.assertEqual(report["sites"][0]["kind"], "indirect")
        outputs = []
        for unit in ("unit.c", "trial/adapted.c"):
            cmd = ["clang-17", "-std=c11", "-D_XOPEN_SOURCE=700", "-I.", unit, "main.c", "-lm", "-o", "run"]
            subprocess.run(cmd, cwd=self.root, check=True, timeout=20)
            outputs.append(subprocess.check_output(["./run"], cwd=self.root, timeout=5))
        self.assertEqual(outputs[0], outputs[1])
        self.assertRegex(outputs[0], rb"^unit.c \d+ 1 0 4 1.25 mm 1\n$")
        self.assertTrue(all(p.read_bytes() == raw for p, raw in before.items()))

    def test_user_strtod_definition_and_no_partial_output(self):
        self.source.write_text(function(ALIAS + CALL, before="double strtod(const char *s,char **e){return 3.0;}"))
        info = analyze(self.source)
        self.assertTrue(info["declares_strtod_body"])
        self.assertEqual(info["eligible"], [])
        self.source.write_text(function(ALIAS + CALL))
        with patch("portlab.project_sites.save", side_effect=OSError("disk full")), self.assertRaises(OSError):
            preview(self.source, self.out)
        self.assertFalse(self.out.exists())
