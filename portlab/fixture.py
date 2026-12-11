"""Produce a new consumer from a seed selected after freezing the generator."""
from datetime import date,timedelta
import random

def relay(seed):
    rng=random.Random(seed)
    name="relay_"+format(rng.getrandbits(40),"010x")
    pairs=[]
    expected=[]
    for i in range(32):
        d=date(1970,1,1)+timedelta(days=rng.randrange((date(2069,1,1)-date(1970,1,1)).days))
        hh,mm,ss=rng.randrange(24),rng.randrange(60),rng.randrange(60)
        pairs.append(f'    {name}("{d:%m/%d/%y}|R{i:02}","{hh:02}:{mm:02}:{ss:02}");')
        expected.append(f"R{i:02} {(d.weekday()+1)%7} {(d-date(d.year,1,1)).days} {3600*hh+60*mm+ss}")
    code='''#include <stdio.h>
#include <time.h>
static void CALLER(const char *message,const char *clock)
{
    struct tm d={0},t={0};
    char *cursor=strptime(message,"%m/%d/%y",&d);
    char *end=strptime(clock,"%T",&t);
    if (!cursor || *cursor!='|' || !end || *end) { puts("reject"); return; }
    printf("%s %d %d %d\\n",cursor+1,d.tm_wday,d.tm_yday,t.tm_hour*3600+t.tm_min*60+t.tm_sec);
}
int main(void) {
'''.replace("CALLER",name)+"\n".join(pairs)+"\n    return 0;\n}\n"
    contract={"locale":"C","failure":"match measured source fields","unknown":"keep native and flag review",
              "callers":{name:["strptime %m/%d/%y","strptime %T"]}}
    return code,contract,"\n".join(expected)+"\n"
