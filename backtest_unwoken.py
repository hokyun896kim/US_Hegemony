#!/usr/bin/env python3
"""안 깨웠거나 막 감지한 산업·종목으로만 조합을 만들면 어땠나. 정의·판정 규칙은 docs/backtest-unwoken.md 앞부분.

    python3 backtest_unwoken.py              # 두 시장 → docs/backtest-unwoken.md
    python3 backtest_unwoken.py --selftest
"""
from __future__ import annotations

import argparse
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import backtest_mix as X
import backtest_timing as T

DOC, MARK = "docs/backtest-unwoken.md", "<!-- RESULTS -->"
NAMES = {"K0": "① 전체에서 (지금 화면)", "K1": "주목 산업 안의 안 깨운 · 막 감지한 종목만", "K2": "K1 먼저, 모자라면 ①",
         "K3": "K1 먼저, 모자라면 안 깨운 종목", "K4": "안 깨운 종목만"}
BASE, ORDER = "K0", ("K1", "K3", "K2", "K4")
SCREEN = "K2"      # 화면(mixPicks)이 쓰는 조합 — 판정 규칙 3 의 결과


def pool(key, top):
    """이익 개선 상위 종목(큰 순) → 살 순서. 앞 묶음을 다 쓰고 뒤 묶음으로 채운다."""
    quiet = lambda m: not m["wake"] and m["rs6"] is not None and m["rs6"] < X.QUIET   # noqa: E731
    k1 = [m for m in top if m["focus"] and (m["wake"] or quiet(m))]
    rest = {"K0": lambda m: m["wake"], "K1": lambda m: False, "K2": lambda m: m["wake"], "K3": quiet, "K4": quiet}[key]
    head = [] if key in ("K0", "K4") else k1
    return head, [m for m in top if rest(m) and m not in head]


def choose(key, top, n=X.N):
    head, rest = pool(key, top)
    got = X.spread_pick(head, n)
    return X.spread_pick(got + rest, n) if rest else got


def plan(key):
    def f(r, ok, rng):
        got = choose(key, [m for m in r["topD"] if ok(m)])
        return got if len(got) >= T.MIN_N else None
    return f


def simulate(market):
    return X.simulate(market, plans={k: plan(k) for k in NAMES}, draws=12,
                      screen=lambda r: choose(SCREEN, r["topD"]))


def usable(me, base):
    """me·base — (연 수익률, 최대 낙폭, 평균 종목 수, 산 날의 비율)"""
    return me[0] >= base[0] - 1 and me[1] >= base[1] - 3 and me[2] >= 8 and me[3] >= .9


def row(v):
    s = X.summary(v)
    return s, (s[0][0], s[0][1], st.mean(z[5] for z in v), st.mean(z[6] for z in v))


def final(R):
    ok = [k for k in ORDER if all(usable(R[m][k][1], R[m][BASE][1]) for m in R)]
    return ok[0] if ok else BASE


def report(got):
    R = {m: {k: row(v) for k, v in x["rules"].items()} for m, x in got.items()}
    L = [f"판정 규칙대로 화면에 쓸 조합: **{final(R)} {NAMES[final(R)]}**", ""]
    for m, x in got.items():
        o = "us" if m == "kr" else "kr"
        L += [f"## {'한국' if m == 'kr' else '미국'} — {x['days'][0]} ~ {x['days'][1]}", "",
              "| 조합 | 연 수익률 | 최대 낙폭 | 벌이÷낙폭 | 앞 반쪽 | 뒤 반쪽 | 평균 종목 수 | 산 날 | 더 낫나 | 쓸 수 있나 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for k in NAMES:
            s, u = R[m][k]
            f = lambda a: f"{a[0]:+.1f}% / {a[1]:.0f}% ({a[2]:.2f})"   # noqa: E731
            L.append(f"| {k} {NAMES[k]} | {s[0][0]:+.1f}% | {s[0][1]:.0f}% | {s[0][2]:.2f} | {f(s[1])} | {f(s[2])} | {u[2]:.1f} | {100 * u[3]:.0f}% | "
                     f"**{'기준' if k == BASE else X.verdict(s, R[m][BASE][0], R[o][k][0], R[o][BASE][0])}** | "
                     f"{'기준' if k == BASE else '예' if usable(u, R[m][BASE][1]) else '아니오'} |")
        L += ["", f"화면 함수와 같은 조합이 나온 달: {x['match'][0]} / {x['match'][1]}", ""]
    return "\n".join(L)


def selftest():
    bad = []

    def t(ok, name):
        print(("  ok   " if ok else "  FAIL ") + name)
        if not ok:
            bad.append(name)

    mk = lambda tk, wake, focus, rs6: {"tk": tk, "sic": tk, "gics": tk, "wake": wake, "focus": focus, "rs6": rs6}   # noqa: E731
    top = [mk("a", True, False, 50), mk("b", False, False, 0), mk("c", False, True, 50), mk("d", True, True, 50), mk("e", False, True, 0), mk("f", False, False, None)]
    ks = {k: "".join(m["tk"] for m in choose(k, top)) for k in NAMES}
    t(ks == {"K0": "ad", "K1": "de", "K2": "dea", "K3": "deb", "K4": "be"}, f"묶음마다 살 종목 ({ks})")
    t("".join(m["tk"] for m in choose("K2", top, 2)) == "de", "앞 묶음이 차면 뒤 묶음을 쓰지 않는다")
    b = (13, -50, 10, 1)
    t(usable((12, -53, 8, .9), b) and not any(usable(x, b) for x in ((11.9, -50, 10, 1), (13, -53.1, 10, 1), (13, -50, 7.9, 1), (13, -50, 10, .89))), "쓸 수 있는 선")
    R = {m: {k: (0, b if k in ("K0", "K2") else (5, -50, 10, 1)) for k in NAMES} for m in ("kr", "us")}
    t(final(R) == "K2", "제안에 가까운 순서로 고른다")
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
