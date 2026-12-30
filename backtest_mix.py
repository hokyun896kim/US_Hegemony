#!/usr/bin/env python3
"""① 에서 열 종목을 나눠 살 때 어떤 조합이 나았나. 정의·판정 규칙은 docs/backtest-mix.md 앞부분.

    python3 backtest_mix.py              # 두 시장 → docs/backtest-mix.md
    python3 backtest_mix.py --selftest
"""
from __future__ import annotations

import argparse
import bisect
import random
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import backtest_industry as BI
import backtest_portfolio as P
import backtest_timing as T

DOC, MARK = "docs/backtest-mix.md", "<!-- RESULTS -->"
N, SECTOR_MAX, DRAWS, QUIET = 10, 3, 300, 10
# 이름, 정렬 열쇠(작을수록 먼저). None 이면 아무거나.
RULES = {
    "M0": ("아무거나 열 개", None),
    "M1": ("산업 나누기", None),
    "M2": ("산업 나누기 + 조용한 것 다섯 · 움직인 것 다섯", None),
    "M3": ("산업 나누기 + 분기 스프레드 큰 순", lambda m: -m["sp"]),
    "M4": ("산업 나누기 + 실적 반응 큰 순", lambda m: -m["ear"]),
    "M5": ("산업 나누기 + 매출 큰 순", lambda m: -(m["rev"] or 0)),
    "M6": ("산업 나누기 + 확인할 것 없는 것 먼저", lambda m: m["warn"] > 0),
    "M7": ("산업 나누기 + 확인할 것 적은 순 → 매출 큰 순", lambda m: (m["warn"], -(m["rev"] or 0))),
}
BASE, FALLBACK = "M0", "M7"
SCREEN = "M3"      # 화면이 쓰는 조합. M7 이 한국에서 훨씬 나빠 결과를 본 뒤 바꿨다(문서의 결론 2)


def spread_pick(xs, n=N, smax=SECTOR_MAX):
    """앞에서부터 산업마다 하나, 큰 업종은 smax 까지. 안 차면 큰 업종 제한 → 산업 제한 순으로 푼다."""
    got = []
    for one, cap in ((1, smax), (1, n), (n, n)):
        for m in xs:
            if len(got) >= n:
                return got
            if m in got or sum(g["sic"] == m["sic"] for g in got) >= one or sum(g["gics"] == m["gics"] for g in got) >= cap:
                continue
            got.append(m)
    return got


def pick(rule, xs, rng, n=N):
    xs = rng.sample(xs, len(xs))
    if rule == "M0":
        return xs[:n]
    if rule == "M2":      # 조용한 것과 움직인 것을 번갈아 — 한쪽이 모자라면 다른 쪽으로 채운다
        a = [m for m in xs if (m["rs6"] if m["rs6"] is not None else 0) < QUIET]
        b = [m for m in xs if m not in a]
        xs = [m for i in range(max(len(a), len(b))) for m in (*a[i:i + 1], *b[i:i + 1])]
    key = RULES[rule][1]
    return spread_pick(sorted(xs, key=key) if key else xs, n)


def simulate(market, log=print, plans=None, draws=DRAWS):
    """plans — {이름: (그 달 판정, 살 수 있나, 난수) → 종목들 또는 None}. None 을 돌려주면 다음 달까지 현금."""
    plans = plans or {r: lambda x, ok, rng, r=r: pick(r, ms, rng) if len(x["wakeD"]) >= T.MIN_N and (ms := [m for m in x["wakeD"] if ok(m)]) else None
                      for r in RULES}
    res, pdict, bdict = BI.judge(market, log=log, start=T.START[market], end=T.END[market])
    days, bench = map(list, zip(*sorted(bdict.items())))
    n, cost, lim, memo = len(days), T.COST[market], T.JUMP[market], {}
    a, z = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    year = round((n - 1) / ((z - a).days / 365.25))

    def path(tk, b, e):
        if (tk, b, e) not in memo:
            if tk not in memo:
                memo[tk] = P.align(days, sorted(pdict[tk].items()))
            p = memo[tk]
            ok = p[b] is not None and all(lim[0] <= p[i] / p[i - 1] - 1 <= lim[1] for i in range(b + 1, e + 1))
            memo[tk, b, e] = P.path(p, None, b, e, None, cost) if ok else None
        return memo[tk, b, e]

    ts = [t for t in sorted(res) if bisect.bisect_right(days, t) < n - 1]
    buy = [bisect.bisect_right(days, t) for t in ts]
    g = [[m for m in res[t]["wakeD"] if m["tk"] in pdict] for t in ts]
    first = next(i for i, x in enumerate(g) if len(x) >= T.MIN_N)
    ts, buy, g = ts[first:], buy[first:], g[first:]
    out, same, seen = {}, 0, 0
    for i, t in enumerate(ts):          # 화면 함수(mixPicks)와 같은 조합인가 — 값이 같은 종목은 목록 순서대로(섞지 않는다)
        if res[t].get("mix") is not None:
            seen += 1
            same += [m["tk"] for m in spread_pick(sorted(res[t]["wakeD"], key=RULES[SCREEN][1]))] == res[t]["mix"]
    for rule, plan in plans.items():
        rng, got = random.Random(7), []
        for d in range(draws):
            off = i = d % 12
            eq, inds, full, days_in = [1.0], [], [], 0
            while i < len(buy):
                e = buy[i + 12] if i + 12 < len(buy) else n - 1
                ps = plan(res[ts[i]], lambda m, b=buy[i], e=e: m["tk"] in pdict and path(m["tk"], b, e), rng)
                step = 12 if ps else 1
                e = buy[i + step] if i + step < len(buy) else n - 1
                if ps:
                    inds.append(len({m["sic"] for m in ps}))
                    full.append(len(ps))
                    days_in += e - buy[i]
                    v = [sum(c) / len(ps) for c in zip(*(path(m["tk"], buy[i], e) for m in ps))]
                else:
                    v = [1.0] * (e - buy[i] + 1)
                eq += [eq[-1] * x for x in v[1:]]
                i += step
            b = [x / bench[buy[off]] for x in bench[buy[off]:]]
            got.append((P.stats(eq, year), *P.halves(eq, year), P.stats(b, year)[0], st.mean(inds or [0]), st.mean(full or [0]), days_in / (n - 1 - buy[off])))
        out[rule] = got
    return {"days": (days[buy[0]], days[-1]), "rules": out, "match": (same, seen)}


def summary(got):
    """300번의 가운데 — ((연 수익률, 최대 낙폭, 벌이÷낙폭) 전체, 앞, 뒤)"""
    return [tuple(st.median(x[k][j] for x in got) for j in (0, 1, 3)) for k in range(3)]


def verdict(me, base, other_me, other_base):
    if not all(a[2] > b[2] for a, b in zip(me, base)):
        return "—"
    return "통과 ✅" if other_me[0][2] > other_base[0][2] else "이 시장만"


def choose(S):
    """두 시장에서 모두 통과한 것 중 나쁜 쪽의 벌이÷낙폭이 가장 높은 것, 없으면 FALLBACK."""
    ok = [r for r in RULES if r != BASE and all(verdict(S[m][r], S[m][BASE], S[o][r], S[o][BASE]) == "통과 ✅"
                                                for m, o in (("kr", "us"), ("us", "kr")))]
    return max(ok, key=lambda r: min(S[m][r][0][2] for m in S)) if ok else FALLBACK


def report(got):
    S = {m: {r: summary(v) for r, v in x["rules"].items()} for m, x in got.items()}
    L = [f"정해 둔 규칙대로면 {choose(S)} · 화면에 쓰는 조합은 **{SCREEN} {RULES[SCREEN][0]}** (이유는 결론)", ""]
    for m, x in got.items():
        o = "us" if m == "kr" else "kr"
        L += [f"## {'한국' if m == 'kr' else '미국'} — {x['days'][0]} ~ {x['days'][1]}", "",
              "| 조합 | 연 수익률 가운데 | 운 나쁜 10% | 최대 낙폭 | 벌이÷낙폭 | 앞 반쪽 | 뒤 반쪽 | 지수를 이긴 비율 | 산업 수 | 판정 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for r, v in x["rules"].items():
            s = S[m][r]
            f = lambda a: f"{a[0]:+.1f}% / {a[1]:.0f}% ({a[2]:.2f})"   # noqa: E731
            L.append(f"| {r} {RULES[r][0]} | {s[0][0]:+.1f}% | {st.quantiles([z[0][0] for z in v], n=10)[0]:+.1f}% | {s[0][1]:.0f}% | "
                     f"{s[0][2]:.2f} | {f(s[1])} | {f(s[2])} | {100 * sum(z[0][0] > z[3] for z in v) / len(v):.0f}% | "
                     f"{st.mean(z[4] for z in v):.1f} | **{'기준' if r == BASE else verdict(s, S[m][BASE], S[o][r], S[o][BASE])}** |")
        L += ["", f"화면 함수와 같은 조합이 나온 달: {x['match'][0]} / {x['match'][1]}", ""]
    return "\n".join(L)


def selftest():
    bad = []

    def t(ok, name):
        print(("  ok   " if ok else "  FAIL ") + name)
        if not ok:
            bad.append(name)

    mk = lambda tk, sic, gics, **k: {"tk": tk, "sic": sic, "gics": gics, "rs6": 0, "sp": 1, "ear": 1, "rev": 1, "warn": 0, **k}   # noqa: E731
    tks = lambda xs: "".join(m["tk"] for m in xs)   # noqa: E731
    xs = [mk("a", 1, "X"), mk("b", 1, "X"), mk("c", 2, "X"), mk("d", 3, "X"), mk("e", 4, "X"), mk("f", 5, "Y")]
    t(tks(spread_pick(xs, 4)) == "acdf", "산업마다 하나, 큰 업종은 셋까지")
    t(tks(spread_pick(xs, 5)) == "acdfe", "안 차면 큰 업종 제한을 먼저 푼다")
    t(tks(spread_pick(xs, 6)) == "acdfeb" and len(spread_pick(xs, 10)) == 6, "그래도 안 차면 같은 산업의 두 번째")
    rng = random.Random(1)
    ys = [mk("a", 1, 1, warn=1, rev=9), mk("b", 2, 2, rev=1), mk("c", 3, 3, rev=5)]
    t(tks(pick("M7", ys, rng)) == "cba" and tks(pick("M5", ys, rng)) == "acb", "확인할 것 적은 순 → 매출 큰 순")
    zs = [mk(str(i), i, i, rs6=0 if i < 8 else 50) for i in range(9)]
    t("8" in tks(pick("M2", zs, rng, 2)), "조용한 것과 움직인 것을 번갈아")
    a, b = (1, -1, .5), (1, -1, .4)
    t(verdict([a] * 3, [b] * 3, [a], [b]) == "통과 ✅" and verdict([a, a, b], [b] * 3, [a], [b]) == "—", "반쪽 둘과 다른 시장까지")
    S = {m: {r: [b] * 3 for r in RULES} for m in ("kr", "us")}
    t(choose(S) == FALLBACK, "통과가 없으면 정해 둔 조합")
    S["kr"]["M3"] = S["us"]["M3"] = [a] * 3
    t(choose(S) == "M3", "통과한 조합을 고른다")
    print("\n" + ("✅ 전부 통과" if not bad else f"❌ {len(bad)}건 실패"))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    if ap.parse_args(argv).selftest:
        return selftest()
    with ProcessPoolExecutor(2) as ex:
        got = dict(zip(("kr", "us"), ex.map(simulate, ("kr", "us"))))
    out = report(got)
    head = Path(DOC).read_text(encoding="utf-8").split(MARK)[0].rstrip()
    Path(DOC).write_text(head + f"\n\n{MARK}\n\n# 결과\n\n" + out + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
