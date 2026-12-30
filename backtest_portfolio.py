#!/usr/bin/env python3
"""계좌 하나를 전략대로 굴리면 얼마나 벌고 얼마나 빠졌나. 정의·판정 규칙은 docs/backtest-portfolio.md 앞부분.

    python3 backtest_portfolio.py              # 두 시장 → docs/backtest-portfolio.md
    python3 backtest_portfolio.py --selftest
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
import backtest_timing as T

DOC, MARK = "docs/backtest-portfolio.md", "<!-- RESULTS -->"
WAIT, YEAR = 120, 250
# 열쇠: (이름, 묶음, 개월, 종목 규칙, 계좌 규칙)
PLANS = {
    "P1": ("① 전체 · 12개월", "all", 12, None, None),
    "P2": ("① 전체 · 6개월", "all", 6, None, None),
    "P3": ("조용한 ① · 12개월", "quiet", 12, None, None),
    "P4": ("이미 움직인 ① · 12개월", "moved", 12, None, None),
    "P5": ("② · 12개월", "doubt", 12, None, None),
    "P6": ("P1 + 지수가 200일 평균 위일 때만 새로 산다", "all", 12, "B4", None),
    "P7": ("P1 + 산 값 −15% 손절", "all", 12, "S1", None),
    "P8": ("P1 + 월말에 지수가 200일 평균 아래면 전부 현금", "all", 12, None, "market"),
    "P9": ("P4 + 월말에 지수가 200일 평균 아래면 전부 현금", "moved", 12, None, "market"),
    "P10": ("P1 + 절반은 늘 현금", "all", 12, None, "half"),
    "P11": ("판정 종목 전체 · 12개월", "pool", 12, None, None),
}
BASE = "P1"
PICKS, DRAWS = (1, 3, 5, 10, 20), 300


def align(days, ser):
    """지수 거래일에 맞춘 종가. 빈 날은 앞 값, 상장 전은 None."""
    d, p = [x[0] for x in ser], [x[1] for x in ser]
    out = []
    for day in days:
        i = bisect.bisect_right(d, day) - 1
        out.append(p[i] if i >= 0 else None)
    return out


def path(px, up, b, e, rule, cost):
    """b 일 종가에 1 을 넣고 e 일까지의 값. 신호는 종가, 거래는 다음 날 종가. up — 지수가 200일 평균 위인 날."""
    if rule == "B4":
        hit = next((i for i in range(b - 1, min(b - 1 + WAIT, e)) if up[i]), None)
        if hit is None:
            return [1.0] * (e - b + 1)
        buy = max(hit + 1, b)
    else:
        buy = b
    out, sold = [1.0] * (buy - b), None
    for i in range(buy, e + 1):
        if sold is None:
            out.append(px[i] / px[buy] * (1 - cost / 100))
            if rule == "S1" and i > buy and px[i - 1] <= px[buy] * 0.85:
                sold = out[-1]
        else:
            out.append(sold)
    return out


def basket(pxs, up, b, e, rule, cost):
    ps = [path(px, up, b, e, rule, cost) for px in pxs]
    return [sum(c) / len(ps) for c in zip(*ps)]


def run(cohorts, n, months, make):
    """계좌를 months 몫으로 나눠 매달 한 몫씩 갈아탄다. cohorts — [(산 날 자리, 종목들 또는 None)], n — 날 수.
    make(종목들, b, e) — 그 몫의 값 경로. 첫 달에는 모든 몫이 같은 종목을 산다. 못 사는 달은 다음 달까지 현금."""
    start = cohorts[0][0]
    eq = [0.0] * (n - start)
    for k in range(months):
        val, m, at = 1.0 / months, 0, start
        due = k or months
        while at < n - 1:
            b, names = cohorts[m]
            nxt = min(due, len(cohorts))
            if names is None:
                nxt = m + 1
            e = cohorts[nxt][0] if nxt < len(cohorts) else n - 1
            v = [1.0] * (e - b + 1) if names is None else make(names, b, e)
            for i, x in enumerate(v[:-1]):
                eq[b + i - start] += val * x
            val *= v[-1]
            at = e
            if nxt >= len(cohorts):
                break
            m = nxt
            due = m + months
        eq[-1] += val
    return eq


def overlay(eq, on, cost):
    """on[i] — i 일에서 다음 날로 넘어갈 때 주식을 든 비율. 비율이 바뀐 만큼 비용의 절반(한쪽)을 낸다."""
    out, prev = [1.0], 1.0
    for i in range(1, len(eq)):
        w = on[i - 1]
        out.append(out[-1] * (1 - abs(w - prev) * cost / 200) * (1 + w * (eq[i] / eq[i - 1] - 1)))
        prev = w
    return out


def stats(eq, year=YEAR):
    """(연 수익률 %, 최대 낙폭 %, 가장 나쁜 1년 %, 연 수익률 ÷ 최대 낙폭)"""
    yrs = (len(eq) - 1) / year
    cagr = ((eq[-1] / eq[0]) ** (1 / yrs) - 1) * 100
    peak, dd = eq[0], 0.0
    for x in eq:
        peak = max(peak, x)
        dd = min(dd, x / peak - 1)
    worst = min((eq[i] / eq[i - year] - 1 for i in range(year, len(eq))), default=0.0)
    return cagr, dd * 100, worst * 100, cagr / -(dd * 100) if dd else 0.0


def simulate(market, log=print):
    res, pdict, bdict = BI.judge(market, log=log, start=T.START[market], end=T.END[market])
    days, bench = map(list, zip(*sorted(bdict.items())))
    slow = T.sma(bench, T.SLOW)
    up = [a is not None and p > a for p, a in zip(bench, slow)]
    n, cost, memo = len(days), T.COST[market], {}
    lim = T.JUMP[market]
    a, z = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    year = round((n - 1) / ((z - a).days / 365.25))      # 한 해 거래일 수(한국과 미국이 다르다)

    def px(tk):
        if tk not in memo:
            memo[tk] = align(days, sorted(pdict[tk].items()))
        return memo[tk]

    def clean(p, b, e):
        return p[b] is not None and all(lim[0] <= p[i] / p[i - 1] - 1 <= lim[1] for i in range(b + 1, e + 1))

    ts = [t for t in sorted(res) if bisect.bisect_right(days, t) < n - 1]
    buy = [bisect.bisect_right(days, t) for t in ts]
    g = [{k: [x for x in v if x in pdict] for k, v in T.groups(res[t]).items()} for t in ts]
    first = next(i for i, x in enumerate(g) if min(len(x[k]) for k in x) >= T.MIN_N)
    ts, buy, g = ts[first:], buy[first:], g[first:]
    s0 = buy[0]
    # 월말에 판단하고 다음 거래일 종가에 바꾼다
    on, w = [], 1.0
    turn = {b: 1.0 if up[b - 1] else 0.0 for b in buy}
    for i in range(s0, n):
        w = turn.get(i, w)
        on.append(w)

    curves = {"지수": [x / bench[s0] for x in bench[s0:]]}
    for key, (_, grp, months, rule, over) in PLANS.items():
        def make(names, b, e, rule=rule):
            ps = [px(tk) for tk in names]
            ps = [p for p in ps if clean(p, b, e)]
            return basket(ps, up, b, e, rule, cost) if ps else [1.0] * (e - b + 1)
        coh = [(b, x[grp] if len(x[grp]) >= T.MIN_N else None) for b, x in zip(buy, g)]
        eq = run(coh, n, months, make)
        if over == "market":
            eq = overlay(eq, on, cost)
        elif over == "half":
            eq = overlay(eq, [0.5] * len(eq), cost)
        curves[key] = eq

    # 몇 종목을 들까 — ① 전체에서 아무거나 N 개, 1년마다 한꺼번에 갈아탄다
    picks, rng = {}, random.Random(7)
    for k in PICKS:
        got = []
        for d in range(DRAWS):
            off, eq = d % 12, [1.0]
            i = off
            while i < len(buy):
                step = 12 if len(g[i]["all"]) >= T.MIN_N else 1      # 살 종목이 없으면 다음 달까지만 현금
                e = buy[i + step] if i + step < len(buy) else n - 1
                pool = [p for p in map(px, g[i]["all"]) if clean(p, buy[i], e)]
                v = basket(rng.sample(pool, min(k, len(pool))), up, buy[i], e, None, cost) if step == 12 and pool else [1.0] * (e - buy[i] + 1)
                eq += [eq[-1] * x for x in v[1:]]
                i += step
            b = [x / bench[buy[off]] for x in bench[buy[off]:]]
            got.append((*stats(eq, year), stats(b, year)[0]))
        picks[k] = got
    return {"days": days[s0:], "curves": curves, "picks": picks, "year": year}


def since_top(curves, days, last=YEAR):
    """지수가 최근 last 거래일 안에서 가장 높았던 날부터 끝까지 {전략: 수익률 %}, 그 날."""
    ix = curves["지수"]
    a = max(range(max(0, len(ix) - last), len(ix)), key=lambda i: ix[i])
    return {k: (e[-1] / e[a] - 1) * 100 for k, e in curves.items()}, days[a]


def halves(eq, year):
    h = len(eq) // 2
    return stats(eq[:h + 1], year), stats(eq[h:], year)


def verdict(me, base, other_me, other_base):
    """me·base — (전체, 앞, 뒤) 의 stats. 벌이/낙폭이 앞뒤 반쪽과 다른 시장에서 모두 기준보다 나아야 한다."""
    r = [a[3] > b[3] for a, b in zip(me, base)]
    if not all(r):
        return "—"
    if other_me[0][3] <= other_base[0][3]:
        return "이 시장만"
    return "더 낫다 ✅" if me[0][0] >= base[0][0] else "덜 벌고 덜 빠진다 ✅"


def report(got):
    L, S = [], {m: {k: (stats(e, x["year"]), *halves(e, x["year"])) for k, e in x["curves"].items()} for m, x in got.items()}
    for m, x in got.items():
        o = "us" if m == "kr" else "kr"
        L += [f"## {'한국' if m == 'kr' else '미국'} — {x['days'][0]} ~ {x['days'][-1]}", "",
              "| 전략 | 연 수익률 | 최대 낙폭 | 가장 나쁜 1년 | 벌이÷낙폭 | 앞 반쪽 | 뒤 반쪽 | 판정 |", "|---|---|---|---|---|---|---|---|"]
        for k in (*PLANS, "지수"):
            a = S[m][k]
            v = "기준" if k == BASE else verdict(a, S[m][BASE], S[o][k], S[o][BASE])
            nm = f"{k} {PLANS[k][0]}" if k in PLANS else ("코스피" if m == "kr" else "S&P 500") + " 그대로 보유"
            f = lambda s: f"{s[0]:+.1f}% / {s[1]:.0f}% ({s[3]:.2f})"   # noqa: E731
            L.append(f"| {nm} | {a[0][0]:+.1f}% | {a[0][1]:.0f}% | {a[0][2]:+.0f}% | {a[0][3]:.2f} | {f(a[1])} | {f(a[2])} | **{v}** |")
        fall, top = since_top(x["curves"], x["days"])
        L += ["", f"최근 1년 중 지수가 가장 높았던 {top} 부터 {x['days'][-1]} 까지 (판정 외)", "", "| 전략 | 수익률 |", "|---|---|"]
        L += [f"| {k + ' ' + PLANS[k][0] if k in PLANS else '지수'} | {fall[k]:+.1f}% |" for k in (*PLANS, "지수")]
        L += ["", "① 에서 아무거나 N 종목을 사서 1년마다 갈아탈 때 (판정 외 · 300번)", "",
              "| 종목 수 | 연 수익률 가운데 | 운 나쁜 10% | 운 좋은 10% | 최대 낙폭 가운데 | 지수를 이긴 비율 |", "|---|---|---|---|---|---|"]
        for k, v in x["picks"].items():
            q = st.quantiles([z[0] for z in v], n=10)
            L.append(f"| {k} | {st.median(z[0] for z in v):+.1f}% | {q[0]:+.1f}% | {q[-1]:+.1f}% | "
                     f"{st.median(z[1] for z in v):.0f}% | {100 * sum(z[0] > z[4] for z in v) / len(v):.0f}% |")
        L.append("")
    return "\n".join(L)


def selftest():
    bad = []

    def t(ok, name):
        print(("  ok   " if ok else "  FAIL ") + name)
        if not ok:
            bad.append(name)

    near = lambda a, b: all(abs(x - y) < 1e-9 for x, y in zip(a, b)) and len(a) == len(b)   # noqa: E731
    up = [False, False, True, True, True, True]
    t(near(path([100, 100, 110, 121, 121, 121], up, 1, 4, None, 0), [1, 1.1, 1.21, 1.21]), "산 날부터 값이 따라간다")
    t(near(path([100, 100, 110, 121, 121, 121], up, 1, 4, "B4", 0), [1, 1, 1, 1]) and
      near(path([100, 100, 110, 100, 200, 200], up, 1, 4, "B4", 0), [1, 1, 1, 2]), "지수가 올라선 다음 날에 산다")
    t(near(path([100, 100, 80, 70, 200], [True] * 5, 1, 4, "S1", 0), [1, 0.8, 0.7, 0.7]), "손절은 다음 날 종가에 팔리고 다시 사지 않는다")
    t(near(align(["1", "2", "3"], [("2", 5), ("4", 9)])[1:], [5, 5]) and align(["1"], [("2", 5)]) == [None], "빈 날은 앞 값, 상장 전은 없음")
    coh = [(0, ["x"]), (2, ["x"]), (4, ["x"]), (6, ["x"])]
    p = [1, 2, 3, 4, 5, 6, 7, 8]
    e = run(coh, 8, 2, lambda names, b, e: [p[i] / p[b] for i in range(b, e + 1)])
    t(near(e, p), "비용이 없으면 갈아타도 값이 이어진다")
    e = run([(0, ["x"]), (2, None), (4, ["x"]), (6, ["x"])], 8, 1, lambda names, b, e: [p[i] / p[b] for i in range(b, e + 1)])
    t(near(e, [1, 2, 3, 3, 3, 3.6, 4.2, 4.8]), "살 종목이 없는 달은 현금")
    t(near(overlay([1, 2, 4, 2], [1, 0, 0, 0], 0), [1, 2, 2, 2]), "현금 비율은 다음 날부터 먹는다")
    t(near(overlay([1, 1, 1], [0, 0, 0], 2), [1, 0.99, 0.99]), "비율이 바뀔 때만 한쪽 비용")
    s = stats([1.0] + [2.0] * 200 + [1.0] * 49 + [1.2])
    t(abs(s[0] - 20) < 1e-6 and abs(s[1] + 50) < 1e-9 and abs(s[2] - 20) < 1e-6, "연 수익률과 최대 낙폭")
    t(since_top({"지수": [1, 9, 4, 5, 3], "P1": [1, 2, 3, 4, 1]}, list("abcde"), 3) == ({"지수": -40.0, "P1": -75.0}, "d"), "최근 꼭대기부터 잰다")
    a, b = (10, -10, 0, 1.0), (10, -20, 0, .5)
    t(verdict((a,) * 3, (b,) * 3, (a,), (b,)) == "더 낫다 ✅" and verdict((a, a, b), (b,) * 3, (a,), (b,)) == "—"
      and verdict((a,) * 3, (b,) * 3, (b,), (b,)) == "이 시장만", "반쪽 둘과 다른 시장까지 봐야 통과")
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
