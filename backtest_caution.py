#!/usr/bin/env python3
"""① 카드의 조심할 점 가운데 무엇이 실제로 나빴나. 정의·판정 규칙은 docs/backtest-caution.md 앞부분.

    python3 backtest_caution.py              # 두 시장 → docs/backtest-caution.md
    python3 backtest_caution.py --selftest
"""
from __future__ import annotations

import argparse
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import backtest_industry as BI
import backtest_report as B

DOC = "docs/backtest-caution.md"
MARK = "<!-- RESULTS -->"
START = {"kr": "2017-04-01", "us": None}
BAD = -20.0        # 6개월 뒤 지수보다 이만큼(%p) 넘게 뒤처지면 '크게 뒤처짐'
GAP = 5.0          # 판정 규칙 1-①
MIN_N = 100        # 판정 규칙 3
MIN_SIDE = 3
FLAGS = {"deep": "6개월 깊은 약세(RS6M < −35%)", "fall": "3개월 아직 하락(RS3M ≤ −8%)",
         "turndown": "매출이 꺾이는 중", "turnup": "매출이 돌아서는 중", "shrink": "매출 감소(비용절감형)",
         "slow": "매출 성장 약함(0~5%)", "huge": "스프레드 과대", "gap": "갭위험 큼"}


def rate(xs):
    return 100.0 * sum(x < BAD for x in xs) / len(xs) if xs else None


def test(rows, key):
    """rows = [(T, 표시 집합, 6개월 초과수익)] → 판정에 쓰는 값."""
    on, off = [r for r in rows if key in r[1]], [r for r in rows if key not in r[1]]
    ts = sorted({r[0] for r in rows})
    cut = ts[len(ts) // 2]
    gap = lambda f: (lambda a, b: None if a is None or b is None else a - b)(   # noqa: E731
        rate([r[2] for r in on if f(r[0])]), rate([r[2] for r in off if f(r[0])]))
    diffs = []
    for t in ts:
        a, b = [r[2] for r in on if r[0] == t], [r[2] for r in off if r[0] == t]
        if len(a) >= MIN_SIDE and len(b) >= MIN_SIDE:
            diffs.append(st.median(a) - st.median(b))
    out = {"n": len(on), "on": rate([r[2] for r in on]), "off": rate([r[2] for r in off]),
           "g1": gap(lambda t: t < cut), "g2": gap(lambda t: t >= cut),
           "med": st.median(diffs) if diffs else None, "nt": len(diffs)}
    if out["n"] < MIN_N:
        out["v"] = "표본 부족"
    else:
        ok = (out["off"] is not None and out["on"] - out["off"] >= GAP and (out["g1"] or 0) > 0
              and (out["g2"] or 0) > 0 and out["med"] is not None and out["med"] < 0)
        out["v"] = "지켜볼 것" if ok else "참고"
    return out


def collect(market, log=print):
    res, pdict, bdict = BI.judge(market, log=log, start=START[market])
    rows = []
    for t, r in sorted(res.items()):
        b = B.forward(bdict, t, 6)
        if not b["ok"]:
            continue
        for d in r.get("wakeD") or []:
            f = B.forward(pdict.get(d["tk"], {}), t, 6)
            if f["ok"]:
                rows.append((t, frozenset(d["risk"]), f["ret"] - b["ret"]))
    return rows


def report(market, rows):
    x = lambda v, s="", d=0: "—" if v is None else f"{v:+.{d}f}{s}" if s == "p" else f"{v:.{d}f}{s}"   # noqa: E731
    ts = sorted({r[0] for r in rows})
    L = [f"## {'한국' if market == 'kr' else '미국'} — {ts[0]} ~ {ts[-1]} · ① 관측 {len(rows):,}건 · "
         f"전체의 크게 뒤처진 비율 {rate([r[2] for r in rows]):.0f}%", "",
         "| 표시 | 붙은 관측 | 붙은 쪽 크게 뒤처짐 | 없는 쪽 | 앞 반쪽 차이 | 뒤 반쪽 차이 | 시점별 중앙값 차이 | 판정 |",
         "|---|---|---|---|---|---|---|---|"]
    for k, nm in FLAGS.items():
        s = test(rows, k)
        L.append(f"| {nm} `{k}` | {s['n']:,} | {x(s['on'], '%')} | {x(s['off'], '%')} | {x(s['g1'], 'p', 1)} | "
                 f"{x(s['g2'], 'p', 1)} | {x(s['med'], 'p', 1)} ({s['nt']}시점) | **{s['v']}** |")
    test_set = set(FLAGS) - {"turnup"}
    L += ["", "조심할 점의 **개수**(위 여덟 가지 중 '돌아서는 중' 제외):", "",
          "| 개수 | 관측 | 크게 뒤처짐 | 6개월 초과수익 중앙 |", "|---|---|---|---|"]
    for lab, f in (("0개", lambda n: n == 0), ("1개", lambda n: n == 1), ("2개", lambda n: n == 2),
                   ("3개 이상", lambda n: n >= 3)):
        v = [r[2] for r in rows if f(len(r[1] & test_set))]
        L.append(f"| {lab} | {len(v):,} | {x(rate(v), '%')} | {x(st.median(v) if v else None, 'p', 1)} |")
    return "\n".join(L)


def one(market):
    return report(market, collect(market))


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

    A, Z = frozenset({"deep"}), frozenset()
    bad = [(f"20{y}-01-31", s, v) for y in range(10, 20) for s, v in [(A, -30.0)] * 10 + [(Z, 5.0)] * 10]
    r = test(bad, "deep")
    t(r["v"] == "지켜볼 것" and r["on"] == 100 and r["off"] == 0 and r["med"] == -35, f"나빴던 표시를 잡는다 ({r['v']})")
    t(test([(a, b, -v) for a, b, v in bad], "deep")["v"] == "참고", "붙은 쪽이 더 좋았으면 참고")
    half = [(a, b, v if a < "2015" else 5.0) for a, b, v in bad]
    t(test(half, "deep")["v"] == "참고", "한쪽 반쪽에서만 나빴으면 참고")
    t(test(bad[:100], "deep")["v"] == "표본 부족", "100건 미만이면 판정하지 않는다")
    t(rate([-20.0, -20.1]) == 50, "정확히 −20%p 는 '넘게' 가 아니다")
    print("\n" + ("✅ 전부 통과" if ok[0] else "❌ 실패"))
    return 0 if ok[0] else 1


if __name__ == "__main__":
    sys.exit(main())
