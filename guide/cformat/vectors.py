"""Generate independent binary64 and TOML inputs, and compute exact decimal text."""
import json
import math
import random
import re
import struct

from capture import check

READS = ["1e999x", "-1e-999x", "1e+x", "-0.0x", "abc", "1.25x", "nan", "+inf",
         "0."+"9"*900, "1e"+"8"*300, "-1e-"+"8"*300, "0x1.0p-1074",
         "2.2250738585072014e-308", "1.7976931348623157e308", "1.7976931348623159e308"]
DEVELOPMENT = [0x4340000000000000, 0x44a52d02c7e14af6, 0x3ff8000000000000,
               0x3ff0000000000001, 0x7fefffffffffffff, 1]


def bits(x):
    return struct.pack(">d", x).hex()


def number(word):
    return struct.unpack(">d", bytes.fromhex(word))[0]


def decimal(spec, word, width=0, precision=0):
    """Independent exact-ratio rounding and presentation, with no C conversion."""
    m = re.fullmatch(r"%([+# 0-]*)(\*|[1-9]\d*)?(?:\.(\*|\d*))?([fFeEgG])", spec)
    flags, w, p, family = m.groups()
    if w != "*":
        width = int(w or "0")
    if p != "*":
        precision = 6 if p is None else int(p or "0")
    if precision < 0:
        precision = 6
    value = number(word)
    n, d = abs(value).as_integer_ratio()

    def rounded(places):
        a, b = n*10**max(0, places), d*10**max(0, -places)
        q, r = divmod(a, b)
        return q + (r*2 > b or (r*2 == b and q % 2 == 1))

    general = family in "gG"
    if general:
        precision = max(1, precision)
    exp = 0
    if n:
        exp = len(str(n)) - len(str(d))
        exp -= n*10**max(0, -exp) < d*10**max(0, exp)
    if family not in "fF":
        significant = precision if general else precision+1
        if rounded(significant-1-exp) >= 10**significant:
            exp += 1
    scientific = family in "eE" or (general and (exp < -4 or exp >= precision))
    frac = precision - (1 if scientific else exp+1) if general else precision
    digits = str(rounded(frac - (exp if scientific else 0))).zfill(frac+1)
    boundary = len(digits)-frac
    tail = digits[boundary:]
    if general and "#" not in flags:
        tail = tail.rstrip("0")
    text = digits[:boundary] + ("."+tail if tail or "#" in flags else "")
    if scientific:
        text += ("E" if family.isupper() else "e") + f"{exp:+03d}"
    sign = "-" if int(word, 16)>>63 else "+" if "+" in flags else " " if " " in flags else ""
    if "-" in flags or width < 0:
        return (sign+text).ljust(abs(width))
    if "0" in flags:
        return sign + text.rjust(width-len(sign), "0")
    return (sign+text).rjust(width)


def jansson(word, precision):
    text = decimal("%.*g", word, precision=precision or 17)
    if "e" in text:
        mantissa, exp = text.split("e")
        return mantissa+"e"+str(int(exp))
    return text if "." in text else text+".0"


def words(data):
    return {row["word"] for name in ("toml", "jansson", "probe") for row in data[name]}


def vectors(seed, exclude=()):
    """Selection uses the public recipe. A later process supplies a fresh seed."""
    rng = random.Random(seed)
    fresh = bool(exclude)
    avoid = set(exclude)
    for w in DEVELOPMENT:
        avoid.add(f"{w:016x}")
    for x in (-9007199254740992.0, 1.25, 4503599627370496.0, -.5):
        avoid.add(bits(x))

    def draw(kind, i):
        while True:
            if kind == "toml":
                x = ((2**53 + (rng.randrange(1, 2**41)<<10)) if i % 5 else rng.randrange(1, 2**22)/8)
                word = bits(-x if i & 1 else x)
            else:
                word = f"{rng.getrandbits(64):016x}"
            if word not in avoid and math.isfinite(number(word)):
                avoid.add(word)
                return word

    toml = []
    for i in range(40 if fresh else 20):
        word = draw("toml", i)
        x = number(word)
        token = f"{x:.1f}" if x.is_integer() else f"{x:.3f}"
        check(bits(float(token)) == word, "Unexpected TOML input rounding")
        toml.append(dict(word=word, token=token))
    j = [dict(word=draw("jansson", i), precision=[0, 6, 17, 18, 23, 24, 30, 31][i%8])
         for i in range(64 if fresh else 32)]
    probe = []
    for family in "fFeEgG":
        for i in range(100):
            pattern = ["%+0*.*", "%#*.*", "% .*", "%-#*.", "%+*", "%0*.*", "%-.*", "%#."]
            form = pattern[i % len(pattern)]
            w, p = (-19 if i%3 == 0 else 27), i
            if form.endswith("."):
                form += str(p)
            probe.append(dict(spec=form+family, word=draw("probe", i), w=w, p=p, mode=0, group="decimal"))

    if not fresh:
        def add(form, word, w=0, p=0, mode=0, group="edge"):
            probe.append(dict(spec=form, word=word, w=w, p=p, mode=mode, group=group))

        for family in "fFeEgG":
            for w in [0, 1 << 63, 1, 0x8000000000000001, 0xfffffffffffff,
                      0x10000000000000, 0x10000000000001, 0x7fefffffffffffff,
                      0x44a52d02c7e14af6, 0x4340000000000000]:
                add("%"+family, f"{w:016x}")
            for x in (2.5, 3.5, -2.5, 9.9999, 9999.875, .0000999999):
                for precision in (0, 4, -7, 99):
                    add("%+0*.*"+family, bits(x), -14 if precision < 0 else 17, precision)
            for mode in (1, 2, 3):
                add("%+*.*"+family, bits(-2.5), -14, 0, mode, "directed")
            for x in (math.inf, -math.inf, math.nan):
                add("%"+family, bits(x), group="nonfinite")
            add("%.*"+family, bits(1.25), p=100, group="range")
            add("%*"+family, bits(1.25), w=100, group="range")
        for family in "aA":
            for w in [0, 1 << 63, 1, 0x10000000000000, 0x7fefffffffffffff, 0x44a52d02c7e14af6]:
                add("%"+family, f"{w:016x}", group="hex")
                add("%.4"+family, f"{w:016x}", group="hex-precision")
    return {"toml": toml, "jansson": j, "probe": probe, "reads": [] if fresh else READS}


def generated(data):
    mid = len(data["toml"])//2
    scalar = "".join(f"v{i} = {r['token']}\n" for i, r in enumerate(data["toml"][:mid]))
    array = ", ".join(r["token"] for r in data["toml"][mid:])
    doc = scalar + f"samples = [{array}]\n"
    cases = "static const struct { uint64_t bits; int precision; } cases[]={\n"
    cases += "".join(f"{{UINT64_C(0x{r['word']}),{r['precision']}}},\n" for r in data["jansson"])
    samples = "typedef struct { uint64_t bits; const char *spec; int w, p, stars, mode; } sample;\n"
    samples += "static const sample rows[] = {\n"
    for r in data["probe"]:
        stars = int("*" in r["spec"].split(".")[0])+2*int(".*" in r["spec"])
        samples += (f'{{UINT64_C(0x{r["word"]}),"{r["spec"]}",{r["w"]},{r["p"]},'
                    f'{stars},{r["mode"]}}},\n')
    samples += "};\nstatic const char *reads[] = {" + ",".join(list(map(json.dumps, data["reads"]))+["NULL"])+"};\n"
    return {"input": doc.encode(), "cases.h": (cases+"};\n").encode(), "samples.h": samples.encode()}

