#!/usr/bin/env python3
"""나눠 살 조합(화면의 mixPicks = K2)을 1·3·6·12·24개월 들고 가면 어땠나. 정의·판정 규칙은 docs/backtest-hold.md 앞부분.

    python3 backtest_hold.py              # 두 시장 → docs/backtest-hold.md
    python3 backtest_hold.py --selftest
"""
from __future__ import annotations

import argparse
import bisect
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import backtest_industry as BI
import backtest_mix as X
import backtest_portfolio as P
import backtest_timing as T
import backtest_unwoken as U

DOC, MARK = "docs/backtest-hold.md", "<!-- RESULTS -->"
HOLDS, BASE, STARTS = (1, 3, 6, 12, 24), 12, 24


def roll(picks, prices, buy, n, hold, off, cost):
    """계좌 하나. picks(i, e) → 그 달 살 종목들(없으면 None), prices(tk) → 날짜 순 시세.
    (바뀐 종목에만 비용을 문 자산, 모두에 문 자산, 바꾼 비율들, 산 날)"""
    i, eq, full, turn, held, days = off, [1.0], [1.0], [], set(), 0
    while i < len(buy):
        e = buy[i + hold] if i + hold < len(buy) else n - 1
        ps = picks(i, e)
        step = hold if ps else 1
        e = buy[i + step] if i + step < len(buy) else n - 1
        new = set(ps or ())
        # 판 종목은 앞 조합에서, 산 종목은 새 조합에서 — 사고파는 비용의 절반씩
        out = len(held - new) / len(held) if held else 0
        inn = len(new - held) / len(new) if new else 0
        if held and new:
            turn.append(inn)
        c = cost / 100 / 2
        eq[-1] *= (1 - c * out) * (1 - c * inn)
        full[-1] *= (1 - c * bool(held)) * (1 - c * bool(new))
        if ps:
            v = [sum(x) / len(ps) for x in zip(*([y / p[buy[i]] for y in p[buy[i]:e + 1]] for p in map(prices, ps)))]
            days += e - buy[i]
        else:
            v = [1.0] * (e - buy[i] + 1)
        eq += [eq[-1] * x for x in v[1:]]
        full += [full[-1] * x for x in v[1:]]
        held, i = new, i + step
    return eq, full, turn, days


def simulate(market, judged=None):
    res, pdict, bdict = judged or BI.judge(market, start=T.START[market], end=T.END[market])
    days, bench = map(list, zip(*sorted(bdict.items())))
    n, lim, px, okd = len(days), T.JUMP[market], {}, {}
    year = round((n - 1) / ((date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days / 365.25))

    def prices(tk):
        if tk not in px:
            px[tk] = P.align(days, sorted(pdict[tk].items()))
        return px[tk]

    def ok(tk, b, e):
        if (tk, b, e) not in okd:
            p = prices(tk) if tk in pdict else None
            okd[tk, b, e] = bool(p) and p[b] is not None and all(lim[0] <= p[j] / p[j - 1] - 1 <= lim[1] for j in range(b + 1, e + 1))
        return okd[tk, b, e]

    ts = [t for t in sorted(res) if bisect.bisect_right(days, t) < n - 1]
    first = next(i for i, t in enumerate(ts) if sum(m["tk"] in pdict for m in res[t]["wakeD"]) >= T.MIN_N)
    ts = ts[first:]
    buy = [bisect.bisect_right(days, t) for t in ts]
    memo = {}

    def picks(i, e):
        if (i, e) not in memo:
            got = U.choose(U.SCREEN, [m for m in res[ts[i]]["topD"] if ok(m["tk"], buy[i], e)])
            memo[i, e] = [m["tk"] for m in got] if len(got) >= T.MIN_N else None
        return memo[i, e]

    out = {}
    for h in HOLDS:
        got = []
        for off in range(STARTS):
            eq, full, turn, din = roll(picks, prices, buy, n, h, off, T.COST[market])
            got.append((P.stats(eq, year), *P.halves(eq, year), P.stats(full, year)[0], st.mean(turn or [0]), din / (n - 1 - buy[off])))
        out[h] = got
    ix = [bench[buy[off]:] for off in range(STARTS)]
    return {"days": (days[buy[0]], days[-1]), "holds": out, "ix": [(P.stats(b, year), *P.halves(b, year)) for b in ix]}


def avoid(S):
    return [h for h in HOLDS if h != BASE and all(S[m][h][0][0] < S[m][BASE][0][0] - 2 for m in S)]


def better(S):
    return [h for h in HOLDS if h != BASE and all(X.verdict(S[m][h], S[m][BASE], S[o][h], S[o][BASE]) == "통과 ✅"
                                                for m, o in (("kr", "us"), ("us", "kr")))]


def report(got):
    S = {m: {h: X.summary(v) for h, v in x["holds"].items()} for m, x in got.items()}
    nm = lambda hs: ", ".join(f"{h}개월" for h in hs) or "없음"   # noqa: E731
    f = lambda a: f"{a[0]:+.1f}% / {a[1]:.0f}% ({a[2]:.2f})"   # noqa: E731
    L = [f"두 시장에서 모두 통과한 기간: **{nm(better(S))}** · 피할 기간: **{nm(avoid(S))}**", ""]
    for m, x in got.items():
        o = "us" if m == "kr" else "kr"
        L += [f"## {'한국' if m == 'kr' else '미국'} — {x['days'][0]} ~ {x['days'][1]}", "",
              "| 보유 기간 | 연 수익률 | 시작 달에 따라 | 최대 낙폭 | 벌이÷낙폭 | 앞 반쪽 | 뒤 반쪽 | 한 번에 바뀌는 비율 | 모두에 비용을 물면 | 산 날 | 판정 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for h, v in x["holds"].items():
            s, c = S[m][h], [z[0][0] for z in v]
            L.append(f"| {h}개월 | {s[0][0]:+.1f}% | {min(c):+.1f} ~ {max(c):+.1f}% | {s[0][1]:.0f}% | {s[0][2]:.2f} | {f(s[1])} | {f(s[2])} | "
                     f"{100 * st.mean(z[4] for z in v):.0f}% | {st.median(z[3] for z in v):+.1f}% | {100 * st.mean(z[5] for z in v):.0f}% | "
                     f"**{'기준' if h == BASE else X.verdict(s, S[m][BASE], S[o][h], S[o][BASE])}** |")
        s = X.summary(x["ix"])
        L += [f"| 지수 그대로 | {s[0][0]:+.1f}% | — | {s[0][1]:.0f}% | {s[0][2]:.2f} | {f(s[1])} | {f(s[2])} | — | — | — | — |", ""]
    return "\n".join(L)


def selftest():
    bad = []

    def t(ok, name):
        print(("  ok   " if ok else "  FAIL ") + name)
        if not ok:
            bad.append(name)

    px = {"a": [1, 2, 4, 4, 4], "b": [1, 1, 1, 1, 2], "c": [1, 1, 1, 3, 3]}
    plan = [["a", "b"], ["a", "c"], None, ["b"]]
    go = lambda h, c, pl=plan: roll(lambda i, e: pl[i], px.get, [0, 1, 2, 3], 5, h, 0, c)   # noqa: E731
    eq, full, turn, din = go(1, 0)
    t([round(x, 6) for x in eq] == [1, 1.5, 2.25, 2.25, 4.5] and eq == full, f"기간마다 같은 금액으로 다시 나눈다 ({eq})")
    t(turn == [.5] and din == 3, f"바뀐 비율 · 현금인 달은 산 날에서 뺀다 ({turn}, {din})")
    eq, full, _, _ = go(1, 2)
    t(abs(eq[-1] - 4.5 * .99 * .995 ** 2 * .99 * .99) < 1e-9 and abs(full[-1] - 4.5 * .99 ** 5) < 1e-9, "계속 든 종목에는 비용을 물지 않는다")
    t([round(x, 6) for x in go(4, 0)[0]] == [1, 1.5, 2.5, 2.5, 3], "오래 들면 중간에 바꾸지 않는다")
    s = lambda c, r: [(c, -50, r)] * 3   # noqa: E731
    S = {m: {1: s(5, .1), 3: s(12, .3), 6: s(9, .2), 12: s(10, .25), 24: s(7 if m == "kr" else 9, .1)} for m in ("kr", "us")}
    t(better(S) == [3] and avoid(S) == [1], "낫다 · 피할 기간은 두 시장이 모두 그럴 때만")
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
