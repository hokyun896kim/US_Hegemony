#!/usr/bin/env python3
"""① 종목을 언제 사고 언제 파나. 정의·판정 규칙은 docs/backtest-timing.md 앞부분.

    python3 backtest_timing.py              # 두 시장 → docs/backtest-timing.md
    python3 backtest_timing.py --selftest
"""
from __future__ import annotations

import argparse
import bisect
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import backtest_industry as BI
import backtest_report as B

DOC = "docs/backtest-timing.md"
MARK = "<!-- RESULTS -->"
START = {"kr": "2017-04-01", "us": None}
COST = {"kr": 0.5, "us": 0.2}
WAIT, FAST, SLOW, RUN = 60, 60, 200, 5
BIG = -20.0
MIN_N = 5
RULES = {"B1": "60일 평균 위에서 산다", "B2": "60일 신고가에 산다", "B3": "10% 눌리면 산다",
         "B4": "지수가 200일 평균 위일 때 산다", "S1": "산 값 −15% 손절", "S2": "고점 −20% 에 판다",
         "S3": "60일 평균 아래 5일이면 판다", "S4": "지수가 200일 평균 아래 5일이면 판다", "S5": "+30% 이익 실현"}


def sma(px, n):
    """i 일까지의 n 일 평균. 모자라면 None."""
    out, s = [], 0.0
    for i, p in enumerate(px):
        s += p - (px[i - n] if i >= n else 0.0)
        out.append(s / n if i >= n - 1 else None)
    return out


def below_run(px, avg, n=RUN):
    """i 일까지 n 거래일 연속 평균 아래였나."""
    out, k = [], 0
    for p, a in zip(px, avg):
        k = k + 1 if a is not None and p < a else 0
        out.append(k >= n)
    return out


class Series:
    def __init__(self, ser):
        self.d = [x[0] for x in ser]
        self.p = [x[1] for x in ser]
        self.fast, self.slow = sma(self.p, FAST), sma(self.p, SLOW)
        self.under_fast, self.under_slow = below_run(self.p, self.fast), below_run(self.p, self.slow)

    def at(self, day):
        """그 날이나 그 앞 마지막 거래일의 자리. 없으면 -1."""
        return bisect.bisect_right(self.d, day) - 1


def trade(s, ix, t, end, rule, cost):
    """(수익률 %, 산 적이 있나). 신호는 종가, 거래는 다음 거래일 종가. 못 재면 None."""
    i0, i1 = s.at(t), bisect.bisect_left(s.d, end)
    if i0 < 0 or i1 >= len(s.d) or i0 + 1 >= i1:
        return None
    p = s.p
    buy = None
    if rule is None or rule[0] == "S":
        buy = i0 + 1
    else:
        for i in range(i0, min(i0 + WAIT, i1 - 1)):
            hi = max(p[max(0, i - FAST + 1):i + 1])
            if rule == "B1":
                hit = s.fast[i] is not None and p[i] > s.fast[i]
            elif rule == "B2":
                hit = i >= FAST - 1 and p[i] >= hi
            elif rule == "B3":
                hit = p[i] < hi * 0.9
            else:
                j = ix.at(s.d[i])
                hit = j >= 0 and ix.slow[j] is not None and ix.p[j] > ix.slow[j]
            if hit:
                buy = i + 1
                break
    if buy is None:
        return 0.0, False
    sell, peak = i1, p[buy]
    if rule and rule[0] == "S":
        for i in range(buy, i1):
            peak = max(peak, p[i])
            if rule == "S1":
                hit = p[i] <= p[buy] * 0.85
            elif rule == "S2":
                hit = p[i] <= peak * 0.8
            elif rule == "S3":
                hit = s.under_fast[i]
            elif rule == "S4":
                j = ix.at(s.d[i])
                hit = j >= 0 and ix.under_slow[j]
            else:
                hit = p[i] >= p[buy] * 1.3
            if hit:
                sell = min(i + 1, i1)
                break
    return (p[sell] / p[buy] - 1) * 100 - cost, True


def collect(market, log=print):
    """[(T, {규칙: (수익률, 샀나)})] — 기준은 열쇠 None."""
    res, pdict, bdict = BI.judge(market, log=log, start=START[market])
    ix = Series(sorted(bdict.items()))
    memo, rows = {}, []
    for t, r in sorted(res.items()):
        end = B.add_months(t, 6)
        got = []
        for d in r.get("wakeD") or []:
            tk = d["tk"]
            if tk not in pdict:
                continue
            s = memo.setdefault(tk, None) or Series(sorted(pdict[tk].items()))
            memo[tk] = s
            out = {k: trade(s, ix, t, end, k, COST[market]) for k in (None, *RULES)}
            if all(v is not None for v in out.values()):
                got.append((t, out))
        if len(got) >= MIN_N:
            rows += got
    return rows


def big(xs):
    return 100.0 * sum(x <= BIG for x in xs) / len(xs) if xs else 0.0


def score(rows, key):
    ts = sorted({t for t, _ in rows})
    cut = ts[len(ts) // 2]
    by = {t: [o for u, o in rows if u == t] for t in ts}
    diff = {t: st.mean(o[key][0] for o in v) - st.mean(o[None][0] for o in v) for t, v in by.items()}
    half = [[d for t, d in diff.items() if t < cut], [d for t, d in diff.items() if t >= cut]]
    loss = lambda k, f: big([o[k][0] for t, o in rows if f(t)])   # noqa: E731
    lo = [loss(key, f) - loss(None, f) for f in (lambda t: True, lambda t: t < cut, lambda t: t >= cut)]
    out = {"mean": st.mean(o[key][0] for _, o in rows), "avg": st.mean(diff.values()),
           "h1": st.mean(half[0]), "h2": st.mean(half[1]),
           "win": 100.0 * sum(d > 0 for d in diff.values()) / len(diff),
           "bought": 100.0 * sum(o[key][1] for _, o in rows) / len(rows),
           "loss": loss(key, lambda t: True), "l": lo[0], "l1": lo[1], "l2": lo[2],
           "med": st.median(o[key][0] for _, o in rows)}
    out["gain_ok"] = out["avg"] >= 0.5 and out["h1"] > 0 and out["h2"] > 0 and out["win"] >= 55
    out["risk_ok"] = out["l"] <= -5 and out["l1"] < 0 and out["l2"] < 0 and out["avg"] >= -1.0
    return out


def verdict(me, other):
    """판정 규칙 1·2."""
    r = []
    if me["gain_ok"]:
        r.append("수익 ✅" if other["avg"] > 0 else "수익 — 한 시장에서만")
    if me["risk_ok"]:
        r.append("손실 ✅" if other["l"] < 0 and other["avg"] >= -1.0 else "손실 — 한 시장에서만")
    return " · ".join(r) or "—"


def report(market, rows, me, other):
    ts = sorted({t for t, _ in rows})
    base = [o[None][0] for _, o in rows]
    L = [f"## {'한국' if market == 'kr' else '미국'} — {ts[0]} ~ {ts[-1]} · {len(ts)}달 · ① 관측 {len(rows):,}건", "",
         f"기준(바로 사서 6개월): 평균 {st.mean(base):+.1f}% · 중앙 {st.median(base):+.1f}% · 20% 넘게 잃은 종목 {big(base):.0f}%", "",
         "| 규칙 | 산 비율 | 종목 평균 | 종목 중앙 | 달 성적 차이 | 앞 반쪽 | 뒤 반쪽 | 나아진 달 | 20% 넘게 잃은 종목 | 줄어든 폭(앞/뒤) | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, nm in RULES.items():
        s = me[k]
        L.append(f"| {k} {nm} | {s['bought']:.0f}% | {s['mean']:+.1f}% | {s['med']:+.1f}% | {s['avg']:+.1f}p | {s['h1']:+.1f}p | "
                 f"{s['h2']:+.1f}p | {s['win']:.0f}% | {s['loss']:.0f}% | {s['l']:+.0f}p ({s['l1']:+.0f} / {s['l2']:+.0f}) | "
                 f"**{verdict(s, other[k])}** |")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    if ap.parse_args(argv).selftest:
        return selftest()
    with ProcessPoolExecutor(2) as ex:
        kr, us = ex.map(collect, ("kr", "us"))
    a, b = ({k: score(x, k) for k in RULES} for x in (kr, us))
    parts = [report("kr", kr, a, b), report("us", us, b, a)]
    head = Path(DOC).read_text(encoding="utf-8").split(MARK)[0].rstrip()
    Path(DOC).write_text(head + f"\n\n{MARK}\n\n# 결과\n\n" + "\n\n".join(parts) + "\n", encoding="utf-8")
    print("\n\n".join(parts))
    return 0


def selftest() -> int:
    import datetime as dt
    ok = [True]

    def t(c, msg):
        print(("  ok   " if c else "  FAIL ") + msg)
        ok[0] = ok[0] and bool(c)

    day = lambda i: (dt.date(2020, 1, 1) + dt.timedelta(days=i)).isoformat()   # noqa: E731
    mk = lambda ps: Series([(day(i), float(p)) for i, p in enumerate(ps)])     # noqa: E731
    run = lambda ps, rule, ix=None: trade(mk(ps), ix or mk([100] * 500), day(249), day(400), rule, 0.0)   # noqa: E731
    near = lambda a, b: a is not None and abs(a[0] - b) < 1e-6   # noqa: E731
    flat = [100] * 251
    t(near(run(flat + [120] * 200, None), 20), "기준은 다음 날 종가에 사서 창 끝에 판다")
    fall = flat + [84, 70] + [50] * 200
    t(near(run(fall, None), -50) and near(run(fall, "S1"), -30), "손절은 신호 다음 날 종가에 팔린다(−15% 가 아니라 −30%)")
    t(near(run(flat + [150, 119, 110] + [50] * 200, "S2"), 10), "고점에서 20% 내려온 다음 날 판다")
    t(near(run(flat + [131, 140] + [90] * 200, "S5"), 40), "+30% 를 넘긴 다음 날 판다")
    t(near(run(flat + [90] * 4 + [80, 70] + [60] * 200, "S3"), -30), "60일 평균 아래 5일째 다음 날 판다")
    down = mk([200 - i * 0.2 for i in range(500)])
    t(run(flat + [120] * 200, "B4", down) == (0.0, False), "지수가 내내 약하면 사지 않고 현금이다")
    t(near(run(flat + [100] * 5 + [105, 110] + [121] * 200, "B1"), 10), "60일 평균을 넘은 다음 날 산다")
    t(near(run(flat + [100] * 5 + [89, 80] + [120] * 200, "B3"), 50), "10% 눌린 다음 날 산다")
    t(run([100 + (i < 249) * (249 - i) * .1 for i in range(251)] + [90] * 250, "B2") == (0.0, False), "신고가가 안 오면 사지 않는다")
    t(trade(mk(flat), mk(flat), day(249), day(400), None, 0) is None, "창 끝 가격이 없으면 세지 않는다")
    o = lambda b, r: {None: (b, True), **{k: (r, True) for k in RULES}}   # noqa: E731
    rows = [(f"20{y}-01-31", o(b, r)) for y in range(10, 20) for b, r in [(-40.0, -15.0)] * 2 + [(10.0, 9.0)] * 8]
    s = score(rows, "S1")
    t(s["gain_ok"] and s["risk_ok"] and abs(s["avg"] - 4.2) < 1e-9 and s["l"] == -20, "손실도 줄고 수익도 나으면 둘 다 통과")
    t(verdict(s, {"avg": -2, "l": 1}) == "수익 — 한 시장에서만 · 손실 — 한 시장에서만", "다른 시장이 반대면 한 시장에서만")
    s = score([(a, o(b[None][0], b[None][0] - 2)) for a, b in rows], "S1")
    t(not s["gain_ok"] and not s["risk_ok"], "더 나쁘면 통과하지 않는다")
    print("\n" + ("✅ 전부 통과" if ok[0] else "❌ 실패"))
    return 0 if ok[0] else 1


if __name__ == "__main__":
    sys.exit(main())
