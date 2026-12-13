"""Build the optional profiles in a fresh directory. No SDK or network used."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"),
                     "Linux with Clang 17 required")
class TestProfiles(unittest.TestCase):
    def test_reviewed_paths(self):
        code=r"""
#include "effects.h"
#include "tiny.h"
#include "short.h"
#include <assert.h>
#include <wchar.h>
#include <math.h>
int main(void) {
    assert(setlocale(LC_ALL, "C"));
    char a[32], b[32];
    int w=0, n=0, used;
    char *end;
    assert(fesetround(FE_TONEAREST)==0);
    int k=pve_effect_snprintf(a,5,"%+*.*g",++w,++n,1.25);
    assert(k==2 && !strcmp(a,"+1") && n==1 && w==1);
    assert(pve_effect_snprintf(NULL,0,"%.2f",1.25)==4);
    assert(pve_effect_snprintf(a,4,"%.2f",1.25)==4 && !strcmp(a,"1.2"));
    /* C-locale wide character encoding failure, on the delegated path. */
    errno=0;
    int native=snprintf(a,sizeof a,"%lc",(wint_t)0x20ac);
    int err=errno;
    errno=0;
    int result=pve_effect_snprintf(b,sizeof b,"%lc",(wint_t)0x20ac);
    assert(result==native && native<0 && errno==err && err==EILSEQ);
    assert(pve_effect_snprintf(a,sizeof a,"abc%n",&n)==3 && n==3);
    assert(pve_effect_snprintf(a,sizeof a,"%Lf %% %d",1.25L,7)==12);
    assert(!strcmp(a,"1.250000 % 7"));
    assert(feclearexcept(FE_ALL_EXCEPT)==0 && feraiseexcept(FE_INVALID)==0);
    errno=EDOM;
    double x=pve_json_number("9007199254740993",&end);
    assert(!*end && x==0x1p53 && errno==EDOM && fetestexcept(FE_ALL_EXCEPT)==FE_INVALID);
    assert(signbit(pve_json_number("-0",NULL)));
    assert(pve_json_number("1.25x",&end)==1.25 && *end=='x');
    const char *stop;
    uint64_t bits;
    assert(!pve_short_word("1e-28",&stop,&bits));
    assert(!pve_short_word("1e+",&stop,&bits));
    assert(!pve_short_word("9999999999999999999e27",&stop,&bits));
    assert(!pve_short_word("18446744073709551615",&stop,&bits));
    assert(pve_short_word("1e27",&stop,&bits));
    assert(pve_short_word("1e-27",&stop,&bits));
    x=pve_tiny_strtod("-1e-999x",&end,&used);
    assert(used && *end=='x' && signbit(x) && x==0.0 && errno==ERANGE);
    assert(fesetround(FE_DOWNWARD)==0);
    x=pve_tiny_strtod("-1e-999x",NULL,&used);
    assert(used && x==-0x1p-1074 && fegetround()==FE_DOWNWARD);
    pve_tiny_strtod("-0.00e-999",NULL,&used);
    assert(!used);
    pve_tiny_strtod("1e-324",NULL,&used);
    assert(!used);
    pve_tiny_strtod("0x1p-1100",NULL,&used);
    assert(!used);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as scratch:
            includes=["-I"+str(ROOT/d) for d in
                      ("decimal","guide/cformat","guide/cformat/profiles","guide/lua/extended")]
            out=Path(scratch)/"profiles"
            subprocess.run(["clang-17","-std=c11","-O2",*includes,"-x","c","-","-lm","-o",out],
                           input=code,text=True,check=True,cwd=scratch,timeout=30)
            subprocess.run([out],check=True,cwd=scratch,timeout=10)
