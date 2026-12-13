"""Deterministic measured expansion. A row hit proposes work; only real builds count."""
from itertools import combinations
from .field import require

LIMIT = 128
MAX_CALLS = 16
ROUNDS = 5


def bits(mask):
    return [1 << i for i in range(mask.bit_length()) if mask >> i & 1]


def initial(n):
    require(1 <= n <= MAX_CALLS, "Expected 1 to 16 eligible calls.")
    all_sites = (1 << n) - 1
    if n <= 6:
        return list(range(1 << n))
    return [0, *bits(all_sites), all_sites, *(all_sites ^ b for b in bits(all_sites))]


def seed(n):
    """For large targets, measure the endpoints before projecting active groups."""
    require(1 <= n <= 63, "At most 63 sites can be grouped.")
    return [0,(1<<n)-1] if n>=16 else initial(n)


def project_wave(sites,builds,scores,full_trace,wave, *, defer_full=False):
    """Observed differences guide proposals, never prove an untested subset."""
    n=len(sites)
    require(16 <= n <= 63, "Grouped schedule requires 16–63 sites.")
    if wave>=ROUNDS or scores[0][0] or not scores[0][1]:
        return []
    full=(1<<n)-1
    winner=pick(sites,builds,scores)
    groups={}
    for i,row in enumerate(full_trace,1):
        if i not in scores[0][1]:continue
        active=sum({1<<j for j,hit,a,b,*_ in row['events'] if hit and a!=b})
        if active:groups[active]=groups.get(active,0)+1
    result={}
    def add(m,reserve=n):
        if m not in scores and len(scores)+len(result)<LIMIT-reserve:
            result[m]=1
    if winner and not (defer_full and wave==1 and winner==full and groups):
        for bit in bits(winner):add(winner^bit,0)
        if wave>1:return list(result)
    if wave==1:
        union=0
        for group in sorted(groups,key=lambda x:(-groups[x],x)):
            union|=group
            add(group)
            for bit in bits(group):add(group^bit)
        if 0<union.bit_count()<=6:
            for k in range(1,union.bit_count()+1):
                for part in combinations(bits(union),k):add(sum(part))
        elif union:
            add(union)
            for bit in bits(union):add(bit)
        else:
            for bit in bits(full):add(bit)
    elif winner is None:
        for m in sorted(scores,key=lambda x:(len(scores[x][0]),len(scores[x][1]),x.bit_count(),x))[:3]:
            for bit in bits(full):add(m^bit)
    return list(result)


def confirmation(mask):
    return sorted({0, mask, *(mask ^ b for b in bits(mask))})


def cost(mask, sites, receipt):
    files = {s['path'] for i, s in enumerate(sites) if mask >> i & 1}
    return [mask.bit_count(), len(files), receipt['patch_bytes'], mask]


def pick(sites, builds, scores):
    return min((m for m, (linux, qnx) in scores.items() if not linux and not qnx),
               key=lambda m: cost(m, sites, builds['a'+str(m)]), default=None)


def replay_v14(sites, builds, scores, full_trace, wave):
    return (project_wave if len(sites)>=16 else expand)(sites,builds,scores,full_trace,wave)


def advance(sites, builds, scores, full_trace, wave):
    """Project first, then test missing partners and complementary blocks.

    A partner may matter only on a row the original already passed. Do not
    discard it merely because it is absent from the failing-row projection.
    A passing superset is never proof that any smaller mask will work.
    """
    n = len(sites)
    if n <= 6 or scores[0][0] or not scores[0][1] or wave >= ROUNDS:
        return []
    if n >= 16 and wave == 1:
        # Measuring every deletion of a large passing endpoint can consume
        # the entire budget before a singleton is tried. Defer its witnesses.
        return project_wave(sites, builds, scores, full_trace, wave, defer_full=True)
    full = (1 << n) - 1
    win = pick(sites, builds, scores)
    jobs = {}

    def add(mask, reserve=0):
        if mask not in scores and len(scores) + len(jobs) < LIMIT-reserve:
            jobs[mask] = None

    if win:
        deletions = [win ^ b for b in bits(win)]
        if all(m in scores for m in deletions):
            return []
        for m in deletions:
            add(m)

    visible = 0
    for i, row in enumerate(full_trace, 1):
        if i in scores[0][1]:
            for j, hit, before, after, *_ in row['events']:
                if hit and before != after:
                    visible |= 1 << j

    if n < 16 and wave == 1:
        for m in expand(sites, builds, scores, full_trace, wave):
            add(m, n)

    # Give priority to partners implicated by regressions on previously
    # passing rows. With no such evidence, keep all possible partners.
    if visible and visible.bit_count() <= 6 and (not win or win.bit_count() > visible.bit_count()+1):
        eligible = (win or full) & ~visible
        changed = 0
        if visible in scores:
            regressed = set(scores[visible][1]) - set(scores[0][1])
            for i, row in enumerate(full_trace, 1):
                if i in regressed:
                    for j, hit, before, after, *_ in row['events']:
                        if hit and before != after:
                            changed |= 1 << j
        reserve = visible.bit_count()+1
        for b in sorted(bits(eligible), key=lambda bit: (not changed & bit, bit)):
            add(visible | b, reserve)

    if not win or win.bit_count() > 3:
        # Keep both halves of a split in play, even if changing everything
        # failed. A subsequent wave still needs real individual removals.
        available = (win or full) & ~visible
        for stride in (2, 4):
            for offset in range(stride):
                part = sum(bits(available)[offset::stride])
                if part:
                    add(visible | part, n)
                    add((win or full) ^ part, n)
    if not jobs and not win:
        return replay_v14(sites, builds, scores, full_trace, wave)
    return list(jobs)


def expand(sites, builds, scores, full_trace, wave):
    """One bounded wave. Never infer the outcome of a subset from its superset."""
    n = len(sites)
    if n <= 6 or scores[0][0] or not scores[0][1] or wave >= ROUNDS:
        return []
    full = (1 << n) - 1
    good = pick(sites, builds, scores)
    proposed = {}
    def add(mask):
        if mask not in scores and len(proposed) + len(scores) < LIMIT:
            proposed[mask] = None
    # A winner needs its own deletion witnesses even when absent from the seed grid.
    if good is not None:
        for b in bits(good):
            add(good ^ b)
        if wave > 1:
            return list(proposed)
    if wave == 1:
        affected = set(scores[0][1])
        activity = {b:set() for b in bits(full)}
        for i, row in enumerate(full_trace, 1):
            for j, hit, before, after, *_ in row['events']:
                if hit and before != after:
                    activity[1 << j].add(i)
        # Retain calls that fix no row alone: their joint effect may be necessary.
        live = [b for b in bits(full) if activity[b] & affected or set(scores[b][1]) < affected]
        useful = [b for b in live if not (set(scores[b][1])-affected) and
                  (affected-set(scores[b][1]) or set(scores[full^b][1])-set(scores[full][1]))]
        core = sum(live)
        add(sum(useful))
        add(core)
        # Exhaust the smaller *active* projection when affordable.
        if 0 < len(live) <= 6:
            for k in range(2,len(live)):
                for c in combinations(live,k):
                    add(sum(c))
        else:
            ranked = sorted(live or bits(full), key=lambda b:
                            (-len(affected - set(scores[b][1])), -len(activity[b] & affected), b))
            for j in range(2,len(ranked)+1):
                add(sum(ranked[:j]))
            for a,b in combinations(ranked,2):
                if len(proposed) + len(scores) >= LIMIT - 2*n:
                    break
                add(a | b)
    elif good is None:
        ranked = sorted(scores, key=lambda m:(len(scores[m][0]),len(scores[m][1]),m.bit_count(),m))
        for m in ranked[:3]:
            for b in bits(full):
                if len(proposed) + len(scores) < LIMIT-n:
                    add(m ^ b)
    return list(proposed)
