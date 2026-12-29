#!/usr/bin/env python3
"""① 에 새로 든 종목이 지수를 +20%p 앞서기까지 걸린 기간. 정의·표시 규칙은 docs/backtest-wake-time.md 앞부분.

    python3 backtest_wake_time.py              # 두 시장 → docs/backtest-wake-time.md
    python3 backtest_wake_time.py --selftest
"""
from __future__ import annotations

import argparse
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import backtest_industry as BI
import backtest_report as B

DOC = "docs/backtest-wake-time.md"
MARK = "<!-- RESULTS -->"
HIT = 20.0
HORIZON = 12
START = {"kr": "2017-04-01", "us": None}
QUIET = 10.0
MIN_N = 100


def path_of(series, bench, t):
    """T 이후 1~12개월째 초과수익(%p) 목록. 하나라도 가격이 없으면 None."""
    out = []
    for mo in range(1, HORIZON + 1):
        b, f = B.forward(bench, t, mo), B.forward(series, t, mo)
        if not (b["ok"] and f["ok"]):
            return None
        out.append(f["ret"] - b["ret"])
    return out


def first_hit(path, hit=HIT):
    """처음 닿은 개월(1~12). 안 닿았으면 None."""
    return next((i for i, x in enumerate(path, 1) if x >= hit), None)


def fresh(res):
    """{T: 새로 ① 에 든 종목}. 첫 시점은 언제 들었는지 몰라 뺀다."""
    out, prev = {}, None
    for t, r in sorted(res.items()):
        now = {d["tk"]: d for d in r.get("wakeD") or []}
        if prev is not None:
            out[t] = [d for tk, d in now.items() if tk not in prev]
        prev = now
    return out


def stat(paths, hit=HIT):
    n = len(paths)
    if not n:
        return None
    hs = [(first_hit(p, hit), p) for p in paths]
    got = [(h, p) for h, p in hs if h]
    return {"n": n,
            **{f"m{k}": round(100 * sum(h <= k for h, _ in got) / n) for k in (3, 6, 12)},
            "med": st.median([h for h, _ in got]) if got else None,
            "back": round(100 * sum(p[-1] < hit for _, p in got) / len(got)) if got else None}


def collect(market, log=print):
    res, pdict, bdict = BI.judge(market, log=log, start=START[market])
    wk, rest = [], []                       # (T, RS6M, 경로)
    for t, ds in fresh(res).items():
        if not B.forward(bdict, t, HORIZON)["ok"]:
            continue
        wake = {d["tk"] for d in res[t]["wakeD"]}
        for d in ds:
            p = path_of(pdict.get(d["tk"], {}), bdict, t)
            if p:
                wk.append((t, d["rs6"], p))
        for tk in res[t]["pool"]:
            if tk not in wake:
                p = path_of(pdict.get(tk, {}), bdict, t)
                if p:
                    rest.append((t, None, p))
    return wk, rest


def row(label, s):
    if not s:
        return f"| {label} | 0 | — | — | — | — | — |"
    md = "—" if s["med"] is None else f"{s['med']:g}개월"
    bk = "—" if s["back"] is None else f"{s['back']}%"
    return f"| {label} | {s['n']:,} | {s['m3']}% | {s['m6']}% | **{s['m12']}%** | {md} | {bk} |"


def report(market, wk, rest):
    P = lambda rows: [r[2] for r in rows]                          # noqa: E731
    ts = sorted({r[0] for r in wk})
    cut = ts[len(ts) // 2]
    L = [f"## {'한국' if market == 'kr' else '미국'} — 출발 {ts[0]} ~ {ts[-1]} · 반쪽 경계 {cut}", "",
         "| 묶음 | 출발 수 | 3개월 안 | 6개월 안 | 12개월 안 | 닿은 종목의 걸린 기간(중앙) | 닿았다가 12개월째 아래 |",
         "|---|---|---|---|---|---|---|"]
    a, b = stat(P(wk)), stat(P(rest))
    L += [row("**① 새로 든 종목 (+20%p)**", a), row("비교 — ① 아닌 판정 종목", b)]
    halves = []
    for nm, f in (("앞 반쪽", lambda t: t < cut), ("뒤 반쪽", lambda t: t >= cut)):
        x, y = (stat(P([r for r in rows if f(r[0])])) for rows in (wk, rest))
        halves.append(x["m12"] > y["m12"])
        L += [row(f"{nm} ①", x), row(f"{nm} 비교", y)]
    L.append(row(f"① 중 출발 때 RS6M < +{QUIET:.0f}%", stat(P([r for r in wk if r[1] is not None and r[1] < QUIET]))))
    for h in (10.0, 30.0):
        L += [row(f"민감도 +{h:.0f}%p ①", stat(P(wk), h)), row(f"민감도 +{h:.0f}%p 비교", stat(P(rest), h))]
    better = a["m12"] > b["m12"] and all(halves)
    L += ["", f"표시 규칙 2 — ① 이 비교보다 높은가(전체·앞·뒤 모두): **{'예' if better else '아니오'}**"
          + ("" if a["n"] >= MIN_N else f" · 출발 {MIN_N}건 미만이라 화면에 숫자를 적지 않는다")]
    return "\n".join(L)


def one(market):
    return report(market, *collect(market))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    if ap.parse_args(argv).selftest:
        return selftest()
    with ProcessPoolExecutor(2) as ex:
        parts = list(ex.map(one, ("kr", "us")))
    head = Path(DOC).read_text(encoding="utf-8").split(MARK)[0].rstrip()
    Path(DOC).write_text(head + f"\n\n{MARK}\n\n# 결과\n\n" + "\n\n".join(parts) + "\n", encoding="utf-8")
    print("\n\n".join(parts))
    return 0


def selftest() -> int:
    ok = [True]

    def t(c, msg):
        print(("  ok   " if c else "  FAIL ") + msg)
        ok[0] = ok[0] and bool(c)

    t(first_hit([5, 19.9, 20, 3]) == 3 and first_hit([1, 2]) is None, "처음 닿은 달을 센다 · 안 닿으면 None")
    W = lambda *a: {"wakeD": [{"tk": x, "rs6": 0} for x in a]}      # noqa: E731
    f = fresh({"2020-01-31": W("A"), "2020-02-29": W("A", "B"), "2020-03-31": W("B"), "2020-04-30": W("A", "B")})
    t({k: [d["tk"] for d in v] for k, v in f.items()} ==
      {"2020-02-29": ["B"], "2020-03-31": [], "2020-04-30": ["A"]}, "새로 든 달만 출발로 센다(첫 시점 제외)")
    s = stat([[25.0] * 12, [0.0] * 5 + [30.0] + [0.0] * 6, [0.0] * 12, [0.0] * 12])
    t(s == {"n": 4, "m3": 25, "m6": 50, "m12": 50, "med": 3.5, "back": 50}, f"비율·중앙·되돌림 ({s})")
    ser = {f"20{20 + i // 12}-{i % 12 + 1:02d}-15": 100.0 + 10 * i for i in range(14)}
    flat = {d: 100.0 for d in ser}
    p = path_of(ser, flat, "2020-01-15")
    t(p and len(p) == 12 and round(p[0], 6) == 10 and round(p[-1], 6) == 120, "초과수익 경로")
    t(path_of(dict(list(ser.items())[:9]), flat, "2020-01-15") is None, "가격이 끊기면 쓰지 않는다")
    print("\n" + ("✅ 전부 통과" if ok[0] else "❌ 실패"))
    return 0 if ok[0] else 1


if __name__ == "__main__":
    sys.exit(main())
