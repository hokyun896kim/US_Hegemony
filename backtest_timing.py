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
# 마지막 목록. 실적 자료를 2026-09 하순까지 모았으므로 다음 분기 실적이 나오기 전 월말까지만 만든다
END = {"kr": "2026-10-31", "us": "2026-09-30"}
COST = {"kr": 0.5, "us": 0.2}
FAST, SLOW, RUN = 60, 200, 5
# 하루에 이보다 크게 튄 값은 시세가 잘못 이어진 것으로 본다(한국은 가격제한폭 ±30%). 묶음 비교에서만 뺀다
JUMP = {"kr": (-0.32, 0.32), "us": (-0.75, 1.5)}
QUIET = 10.0      # RS6M 이 이보다 낮으면 '아직 조용'
# 묶음: (이름, 창 개월, 신호를 기다리는 거래일)
SETS = {"all": ("① 전체 · 6개월", 6, 60), "quiet": ("조용한 ① · 12개월", 12, 120), "doubt": ("② · 12개월", 12, 120)}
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

    def broken(self, a, b, lim):
        """(a, b] 사이에 말이 안 되는 하루 변동이 있나."""
        i, j = bisect.bisect_right(self.d, a), bisect.bisect_right(self.d, b)
        return any(not lim[0] <= self.p[k] / self.p[k - 1] - 1 <= lim[1] for k in range(max(i, 1), j))

    def at(self, day):
        """그 날이나 그 앞 마지막 거래일의 자리. 없으면 -1."""
        return bisect.bisect_right(self.d, day) - 1


def trade(s, ix, t, end, rule, cost, wait=60):
    """(수익률 %, 산 적이 있나). 신호는 종가, 거래는 다음 거래일 종가. 못 재면 None."""
    i0, i1 = s.at(t), bisect.bisect_left(s.d, end)
    if i0 < 0 or i1 >= len(s.d) or i0 + 1 >= i1:
        return None
    p = s.p
    buy = None
    if rule is None or rule[0] == "S":
        buy = i0 + 1
    else:
        for i in range(i0, min(i0 + wait, i1 - 1)):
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


def groups(r):
    """한 시점의 판정 → 묶음마다 티커."""
    w = r.get("wakeD") or []
    q = [d["tk"] for d in w if d["rs6"] is not None and d["rs6"] < QUIET]
    return {"all": [d["tk"] for d in w], "quiet": q,
            "moved": [d["tk"] for d in w if d["rs6"] is not None and d["rs6"] >= QUIET],
            "doubt": [d["tk"] for d in r.get("doubtD") or []], "pool": r.get("pool") or []}


def collect(market, log=print):
    """({묶음: [(T, {규칙: (수익률, 샀나)})]}, {(묶음, 개월): [(T, 묶음 평균 − 판정 종목 평균)]}) — 기준은 열쇠 None."""
    res, pdict, bdict = BI.judge(market, log=log, start=START[market], end=END[market])
    ix, memo = Series(sorted(bdict.items())), {}

    def ser(tk):
        if tk not in memo:
            memo[tk] = Series(sorted(pdict[tk].items()))
        return memo[tk]

    rows, own = {k: [] for k in SETS}, {}
    for t, r in sorted(res.items()):
        g = {k: [x for x in v if x in pdict] for k, v in groups(r).items()}
        for k, (_, months, wait) in SETS.items():
            end, got = B.add_months(t, months), []
            for tk in g[k]:
                out = {n: trade(ser(tk), ix, t, end, n, COST[market], wait) for n in (None, *RULES)}
                if all(v is not None for v in out.values()):
                    got.append((t, out))
            if len(got) >= MIN_N:
                rows[k] += got
        for months in (6, 12):
            end = B.add_months(t, months)
            avg = {}
            for k in ("quiet", "moved", "doubt", "pool"):
                v = [x[0] for x in (trade(ser(tk), ix, t, end, None, COST[market]) for tk in g[k]
                                 if not ser(tk).broken(t, B.add_months(end, 1), JUMP[market])) if x]
                avg[k] = st.mean(v) if len(v) >= MIN_N else None
            for k in ("quiet", "moved", "doubt"):
                if avg[k] is not None and avg["pool"] is not None:
                    own.setdefault((k, months), []).append((t, avg[k] - avg["pool"]))
    return rows, own


def big(xs):
    return 100.0 * sum(x <= BIG for x in xs) / len(xs) if xs else 0.0


def score(rows, key, x=1.0):
    """x — 창이 6개월의 몇 배인가. 수익·대가 기준을 같은 배로 잡는다."""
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
    out["gain_ok"] = out["avg"] >= 0.5 * x and out["h1"] > 0 and out["h2"] > 0 and out["win"] >= 55
    out["risk_ok"] = out["l"] <= -5 and out["l1"] < 0 and out["l2"] < 0 and out["avg"] >= -1.0 * x
    return out


def verdict(me, other, x=1.0):
    """판정 규칙 1·2."""
    r = []
    if me["gain_ok"]:
        r.append("수익 ✅" if other["avg"] > 0 else "수익 — 한 시장에서만")
    if me["risk_ok"]:
        r.append("손실 ✅" if other["l"] < 0 and other["avg"] >= -1.0 * x else "손실 — 한 시장에서만")
    return " · ".join(r) or "—"


def report(market, key, rows, me, other):
    nm, months, _ = SETS[key]
    ts = sorted({t for t, _ in rows})
    base = [o[None][0] for _, o in rows]
    L = [f"## {'한국' if market == 'kr' else '미국'} · {nm} — {ts[0]} ~ {ts[-1]} · {len(ts)}달 · 관측 {len(rows):,}건", "",
         f"기준(바로 사서 {months}개월): 평균 {st.mean(base):+.1f}% · 중앙 {st.median(base):+.1f}% · 20% 넘게 잃은 종목 {big(base):.0f}%", "",
         "| 규칙 | 산 비율 | 종목 평균 | 종목 중앙 | 달 성적 차이 | 앞 반쪽 | 뒤 반쪽 | 나아진 달 | 20% 넘게 잃은 종목 | 줄어든 폭(앞/뒤) | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, rn in RULES.items():
        s = me[k]
        L.append(f"| {k} {rn} | {s['bought']:.0f}% | {s['mean']:+.1f}% | {s['med']:+.1f}% | {s['avg']:+.1f}p | {s['h1']:+.1f}p | "
                 f"{s['h2']:+.1f}p | {s['win']:.0f}% | {s['loss']:.0f}% | {s['l']:+.0f}p ({s['l1']:+.0f} / {s['l2']:+.0f}) | "
                 f"**{verdict(s, other[k], months / 6)}** |")
    return "\n".join(L)


def own_report(own):
    L = ["## 묶음 자체의 성적 — 그 달 판정 종목 전체를 산 것과의 차이(판정 외)", "",
         "하루에 말이 안 되게 튄 시세(한국 ±32% · 미국 −75%/+150% 밖)가 창에 든 종목은 뺐다.", "",
         "| 시장 | 묶음 | 창 | 평균 차이 | 앞 반쪽 | 뒤 반쪽 | 나은 달 | 달 수 |", "|---|---|---|---|---|---|---|---|"]
    names = {"quiet": "조용한 ①", "moved": "이미 움직인 ①", "doubt": "②"}
    for mk, o in own.items():
        for (k, months), v in sorted(o.items(), key=lambda x: (x[0][1], list(names).index(x[0][0]))):
            d, h = [x for _, x in v], len(v) // 2
            L.append(f"| {'한국' if mk == 'kr' else '미국'} | {names[k]} | {months}개월 | {st.mean(d):+.1f}p | {st.mean(d[:h]):+.1f}p | "
                     f"{st.mean(d[h:]):+.1f}p | {100 * sum(x > 0 for x in d) / len(d):.0f}% | {len(d)} |")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    if ap.parse_args(argv).selftest:
        return selftest()
    with ProcessPoolExecutor(2) as ex:
        got = dict(zip(("kr", "us"), ex.map(collect, ("kr", "us"))))
    parts = []
    for key, (_, months, _) in SETS.items():
        sc = {m: {k: score(got[m][0][key], k, months / 6) for k in RULES} for m in got}
        parts += [report(m, key, got[m][0][key], sc[m], sc["us" if m == "kr" else "kr"]) for m in got]
    parts.append(own_report({m: got[m][1] for m in got}))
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
    j = mk(flat + [100, 140] + [140] * 50)
    t(j.broken(day(249), day(260), JUMP["kr"]) and not j.broken(day(252), day(260), JUMP["kr"]) and not j.broken(day(249), day(260), JUMP["us"]),
      "말이 안 되게 튄 날이 창에 있으면 잡는다")
    r = {"wakeD": [{"tk": "a", "rs6": 9.9}, {"tk": "b", "rs6": 10}, {"tk": "c", "rs6": None}], "doubtD": [{"tk": "d", "rs6": 50}]}
    g = groups(r)
    t((g["quiet"], g["moved"], g["doubt"], g["all"]) == (["a"], ["b"], ["d"], ["a", "b", "c"]), "조용한 쪽은 RS6M < +10% 만")
    t(trade(mk(flat + [100] * 80 + [105, 110] + [121] * 200), mk([100] * 600), day(249), day(500), "B1", 0, 60) == (0.0, False)
      and near(trade(mk(flat + [100] * 80 + [105, 110] + [121] * 200), mk([100] * 600), day(249), day(500), "B1", 0, 120), 10), "기다리는 날수를 지킨다")
    print("\n" + ("✅ 전부 통과" if ok[0] else "❌ 실패"))
    return 0 if ok[0] else 1


if __name__ == "__main__":
    sys.exit(main())
