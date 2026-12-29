#!/usr/bin/env python3
"""네이버 금융에서 한국 상장사 분기 실적을 받는다 — 잠정실적 구간을 메우려고.

왜 DART 로 부족한가
-------------------
    6/30 분기말
      ├─ 7월 말   잠정실적(공정공시)   ← 시장이 보는 시점 · 네이버가 반영
      ├─ 8/14     반기보고서(법정)     ← DART 재무제표 API
      └─ 8월 하순 yfinance 반영        ← 우리가 보던 시점

DART 는 4~6주를 2주로 줄인다. 그런데 **잠정실적은 DART 재무제표 API 에 없다**
(공정공시 문서 안에 있다). 선취매 도구에서 정작 중요한 건 그 잠정 구간이다.
네이버는 FnGuide 를 통해 잠정을 반영하므로 그 구간을 메울 수 있다.

대신 값의 성격이 다르다 — **잠정은 확정이 아니다.** 그래서 이 모듈이 준 숫자는
출처를 반드시 함께 남긴다(q_src). 확정(DART)이 나오면 확정이 이긴다.

제일 위험한 것 — 추정치를 실적으로 먹는 것
------------------------------------------
네이버 실적 표에는 **아직 오지 않은 분기의 컨센서스가 (E) 로 같이 들어있다.**
그걸 실적으로 읽으면 '진짜 가속(realAccel)' 판정에 남의 예상치를 먹이는 셈이 된다.
이 도구가 하려는 일과 정반대다. 그래서:
  · 기간 표기에 E/추정/전망 이 붙으면 버린다
  · 아직 끝나지 않은 분기는 버린다(기말일 > 오늘)
  · 그러고도 남은 값은 상식 검사를 통과해야 한다

확인된 응답 형태 (2026-08-08, Actions 프로브 실측 · 005930)
-----------------------------------------------------------
    최상위      ['itemCode', 'financePeriodType', 'financeInfo', 'corporationSummary']
    계정 행     {'title': '매출액', 'columns': {'202603': ..., ...}}
    단위        **억원** (DART 는 원 — 정확히 1e8 배 차이)
    최신 분기   2026-06-30  ← DART 는 2026-03-31 까지였다. 이 한 분기가 목적이다.

이 모듈을 만든 환경에서는 네이버에 네트워크가 닿지 않아(프록시 403) 개발 중에는
응답을 못 봤다. DART 에서 형태를 가정하고 파서를 썼다가 **기간이 다른 두 컬럼을
섞어 매출이 음수인 분기를 만든 적이 있어서**, 이번엔 순서를 바꿨다.

  1. **트리 모양을 가정하지 않는다.** JSON 어디에 있든 계정명으로 찾아 들어간다.
     중첩이 달라져도, 키 이름이 바뀌어도 계정명만 맞으면 걸린다.
     (자가진단이 서로 다른 세 가지 중첩에서 같은 값을 읽는지 확인한다.)
  2. `--probe` 로 실제 응답을 먼저 보고 나서 확정했다. 위 '확인된 응답 형태' 가
     그 결과다. 네이버가 구조를 바꾸면 프로브를 다시 돌려 갱신한다.

  python naver.py --selftest        # 네트워크 없이 파싱 검증
  python naver.py --probe 005930    # 실제 응답 구조 확인
  python naver.py --names           # 데이터 파일의 종목명을 한글로 바꾼다
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date

# 실측(프로브)으로 확인한 순서. 모바일 API 가 JSON 이라 HTML 을 긁는 것보다
# 훨씬 덜 깨진다. .../finance/quarterly 는 404 라 뺐다.
ENDPOINTS = [
    "https://m.stock.naver.com/api/stock/{code}/finance/quarter",   # 200 · 분기 손익
    "https://m.stock.naver.com/api/stock/{code}/integration",       # 200 · 예비
]

UA = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json, text/plain, */*",
}

NAME_URL = "https://m.stock.naver.com/api/stock/{code}/basic"   # 200 · stockName
NAMES_KR = "data/names_kr.json"
NAMES_DAYS = 30      # 사명 변경은 드물다 — 한 달에 한 번만 다시 확인한다

REV_NAMES = ("매출액", "수익(매출액)", "영업수익", "매출", "수익")
OP_NAMES = ("영업이익", "영업이익(손실)")

# 추정치 표시. 하나라도 걸리면 그 기간은 버린다.
EST_MARKS = ("(E)", "(e)", "추정", "전망", "컨센서스", "예상")

_last = 0.0


def _throttle(sec: float = 0.25) -> None:
    global _last
    dt = time.time() - _last
    if dt < sec:
        time.sleep(sec - dt)
    _last = time.time()


def _get(url: str, timeout: int = 20):
    _throttle()
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def names(codes, cache: str = NAMES_KR, today: date | None = None, get=None, log=print) -> dict:
    """{6자리 코드: 한글 종목명}. 증권 앱에서 보는 이름과 같다.

    야후는 영문 법인명만 준다(Samsung Heavy Industries Co.). 이름은 표시용이라
    못 받아도 빌드를 막지 않는다 — 아는 이름만 돌려주고 나머지는 영문이 남는다.
    """
    get = get or _get
    now = (today or date.today()).isoformat()
    try:
        with open(cache, encoding="utf-8") as f:
            known = json.load(f)
    except Exception:
        known = {}
    def old(c):
        try:
            return (date.fromisoformat(now) - date.fromisoformat(known[c]["at"])).days >= NAMES_DAYS
        except Exception:
            return True
    miss = got = 0
    for c in dict.fromkeys(codes):
        if not old(c):
            continue
        try:
            js = get(NAME_URL.format(code=c))
            nm = str(js.get("stockName") or "").strip()
            if str(js.get("itemCode") or c) != c or not nm:
                raise ValueError("이름 없음")
            known[c] = {"nm": nm, "at": now}
            got += 1
            miss = 0
        except Exception:
            miss += 1
            if miss >= 5:      # 막힌 것이다. 종목마다 시간 초과를 기다리지 않는다
                log("  [!] 네이버 종목명이 연달아 실패 — 아는 이름만 씁니다")
                break
    if got:
        os.makedirs(os.path.dirname(cache) or ".", exist_ok=True)
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(known.items())), f, ensure_ascii=False, indent=0)
            f.write("\n")
        log(f"  한글 종목명 {got}건 새로 받음 (모두 {len(known)}건)")
    return {c: v["nm"] for c, v in known.items() if v.get("nm")}


def put_names(members, ko: dict) -> int:
    """영문 이름을 한글로 바꾸고 원래 이름은 en 에 남긴다(영문 검색용)."""
    n = 0
    for m in members:
        nm = ko.get(str(m.get("tk") or "").split(".")[0])
        if not nm:
            continue
        if m.get("nm") and m["nm"] != nm and not re.search("[가-힣]", m["nm"]):
            m["en"] = m["nm"]
        m["nm"] = nm
        n += 1
    return n


def apply_names(tree: str = "data/tree_kr.json", others=("data/changes-kr.json", "data/review-kr.json")) -> int:
    """이미 만들어진 데이터 파일의 이름만 한글로 바꾼다. 여러 번 돌려도 같다."""
    with open(tree, encoding="utf-8") as f:
        raw = f.read()
    d = json.loads(raw)
    ms = [m for s in d["subs"] for m in s["members"]] + (d.get("flips") or [])
    docs = [(tree, raw, d)]
    for p in others:
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                raw = f.read()
            docs.append((p, raw, json.loads(raw)))
    rows = [x for _, _, o in docs[1:] for x in walk(o) if x.get("tk")]
    ko = names([m["tk"].split(".")[0] for m in ms + rows])
    print(f"  한글 이름 {put_names(ms, ko)}/{len(ms)}종목")
    put_names(rows, ko)
    for x in rows:
        x.pop("en", None)
    for p, raw, o in docs:
        # 파일마다 쓰던 모양(빈칸·끝 줄바꿈)을 지켜 이름만 바뀐 것으로 남긴다
        sep = (", ", ": ") if '": ' in raw[:200] else (",", ":")
        with open(p, "w", encoding="utf-8") as f:
            f.write(json.dumps(o, ensure_ascii=False, separators=sep) + ("\n" if raw.endswith("\n") else ""))
    return 0


def _norm(s) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def _num(s):
    """'1,234' · '-1,234' · '(1,234)' · '' → float | None."""
    if s is None or isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().replace(",", "").replace(" ", "")
    if not t or t in ("-", "—", "N/A"):
        return None
    neg = t.startswith("(") and t.endswith(")")
    if neg:
        t = t[1:-1]
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def walk(obj):
    """중첩 JSON 안의 모든 dict 를 훑는다.

    응답 트리 모양을 가정하지 않기 위해서다. 네이버가 한 겹 더 감싸거나
    키 이름을 바꿔도 계정명만 그대로면 계속 찾아진다.
    """
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def is_estimate(*texts) -> bool:
    """이 기간이 추정치인가. 하나라도 표시가 붙으면 참."""
    for t in texts:
        s = str(t or "")
        if any(m in s for m in EST_MARKS):
            return True
        # '2026.09(E)' 처럼 붙는 경우 외에 'E' 단독 접미도 본다
        if re.search(r"\d\s*\(?\s*E\s*\)?$", s):
            return True
    return False


def q_end(period) -> str | None:
    """'2026.06' · '202606' · '2026/06' · '2026-06-30' → '2026-06-30'.

    분기말이 아닌 달(예: 2026.05)이면 None — 분기 데이터가 아니다.
    """
    s = re.sub(r"[^\d]", "", str(period or ""))
    if len(s) < 6:
        return None
    y, m = int(s[:4]), int(s[4:6])
    if not (1990 <= y <= 2100):
        return None
    return {3: f"{y}-03-31", 6: f"{y}-06-30",
            9: f"{y}-09-30", 12: f"{y}-12-31"}.get(m)


def _rows_by_account(js):
    """계정명 → {기간: 값} 을 트리 전체에서 모은다.

    dict 안에 계정명처럼 보이는 값이 있고 그 옆에 기간별 숫자가 있으면 잡는다.
    기간 키는 '202606' / '2026.06' 처럼 연월로 읽히는 것만 쓴다.
    """
    found: dict[str, dict[str, float]] = {}
    names = {_norm(n) for n in REV_NAMES + OP_NAMES}

    for d in walk(js):
        # 이 dict 가 어떤 계정을 가리키는가
        label = None
        for k in ("title", "name", "accountName", "account_nm", "label", "key"):
            if _norm(d.get(k)) in names:
                label = _norm(d.get(k))
                break
        if not label:
            continue

        # 같은 dict(또는 그 안의 columns/values)에서 기간별 값을 긁는다
        buckets = [d]
        for k in ("columns", "values", "data", "list", "periods"):
            v = d.get(k)
            if isinstance(v, (dict, list)):
                buckets.append(v)

        per: dict[str, float] = {}
        for b in buckets:
            items = b.items() if isinstance(b, dict) else \
                    [(x.get("key") or x.get("period") or x.get("title"), x)
                     for x in b if isinstance(x, dict)]
            for pk, pv in items:
                e = q_end(pk)
                if not e:
                    continue
                # 값이 dict 로 한 겹 더 싸여 있는 경우까지 본다
                raw = pv
                if isinstance(pv, dict):
                    raw = next((pv.get(x) for x in ("value", "amount", "v")
                                if pv.get(x) is not None), None)
                    if is_estimate(pv.get("title"), pv.get("key"), pv.get("type")):
                        continue
                if is_estimate(pk):
                    continue
                n = _num(raw)
                if n is not None:
                    per[e] = n
        if per:
            found.setdefault(label, {}).update(per)
    return found


def _pick(found, names):
    for n in names:
        v = found.get(_norm(n))
        if v:
            return v
    return {}


def quarters(code: str, today: date | None = None, js=None, log=print):
    """최근 분기들의 (기말일, 매출, 영업이익). 최신이 뒤. 실패하면 빈 목록.

    네이버 분기 표는 이미 '분기' 단위라 DART 처럼 누적을 차분할 필요가 없다.
    대신 추정치가 섞여 들어오는 게 위험해서 거기에 방어를 몰아두었다.
    """
    today = today or date.today()
    if js is None:
        js = None
        for ep in ENDPOINTS:
            try:
                js = _get(ep.format(code=code))
                break
            except Exception:
                continue
        if js is None:
            return []

    found = _rows_by_account(js)
    rev, op = _pick(found, REV_NAMES), _pick(found, OP_NAMES)
    out = []
    for e in sorted(set(rev) | set(op)):
        if e > today.isoformat():      # 아직 끝나지 않은 분기 = 추정치
            continue
        r, o = rev.get(e), op.get(e)
        if r is None and o is None:
            continue
        if r is not None and r < 0:    # 매출은 음수일 수 없다
            log(f"  {code} {e} 매출이 음수({r}) — 버린다")
            continue
        out.append((e, r, o))
    return out


def splice(dart_qs, naver_qs, log=print):
    """DART(확정) 위에 네이버(잠정)의 '더 최근 분기'만 얹는다.

    돌려주는 값: (분기목록, 붙인 잠정 분기 수)

    확정이 있으면 확정이 이긴다. 네이버는 DART 가 아직 못 준 최근 분기만 채운다.

    **여기가 새 사고가 날 자리다.** 두 소스는 단위가 다르다. 실측(005930):

        DART   2026-03-31  매출 133,873,444,000,000   ← 원
        네이버 2026-03-31  매출         1,338,734      ← 억원 (정확히 1e8 배)

    그대로 이어 붙여 TTM 을 만들면 매출이 1억 배가 되고, 그 숫자는 '엄청난
    성장'처럼 보인다. DART 에서 기간이 다른 두 컬럼을 섞었던 것과 같은 사고다.

    그래서 **겹치는 분기로 배수를 알아내고 맞춘 뒤에** 붙인다. 인정하는 배수는
    10의 거듭제곱뿐이다 — 어중간한 배수(예: 1.4배)는 단위 문제가 아니라 계정
    정의가 다른 것이므로 붙이면 안 된다. 대조할 분기가 2개 미만이면 우연일 수
    있으므로 역시 붙이지 않는다.
    """
    if not naver_qs:
        return dart_qs, 0
    if not dart_qs:
        return [], 0          # 대조할 기준이 없으면 잠정만으로 시작하지 않는다

    last = max(e for e, _, _ in dart_qs)
    if not [e for e, _, _ in naver_qs if e > last]:
        return dart_qs, 0     # 얹을 게 없으면 대조 자체가 불필요

    d_by = {e: r for e, r, o in dart_qs if r}
    n_by = {e: r for e, r, o in naver_qs if r}
    common = sorted(set(d_by) & set(n_by))
    ratios = [n_by[e] / d_by[e] for e in common]
    if len(ratios) < 2:
        log(f"  네이버: 대조할 분기가 {len(ratios)}개뿐 — 우연일 수 있어 붙이지 않는다")
        return dart_qs, 0

    f = _unit_factor(ratios)
    if f is None:
        rs = ", ".join(f"{r:.4g}" for r in sorted(ratios))
        log(f"  네이버: 겹치는 분기 비율이 일정한 10의 거듭제곱이 아니다({rs}) "
            f"— 계정 정의가 다르다고 보고 붙이지 않는다")
        return dart_qs, 0

    # 네이버 값을 DART 단위로 되돌린다
    extra = [(e, None if r is None else r / f, None if o is None else o / f)
             for e, r, o in naver_qs if e > last]
    unit = "" if f == 1 else f" (단위 {1/f:,.0f}배 보정)"
    log(f"  네이버: 잠정 {len(extra)}개 분기를 얹는다"
        f"({', '.join(e for e, _, _ in extra)}) — 겹치는 {len(common)}개로 대조 통과{unit}")
    return sorted(dart_qs + extra), len(extra)


def _unit_factor(ratios):
    """겹치는 분기 비율에서 단위 배수를 찾는다. 못 찾으면 None.

    DART 는 원, 네이버는 억원으로 준다(실측: 1e8 배). 10의 거듭제곱만 인정하고,
    **겹치는 모든 분기가 같은 배수로 설명돼야** 통과시킨다. 하나라도 어긋나면
    단위가 아니라 정의가 다른 것이다.

    허용 오차 3% — 네이버가 억원 단위로 반올림하므로 작은 회사일수록 오차가 크다.
    """
    mid = sorted(ratios)[len(ratios) // 2]
    if mid <= 0:
        return None
    f = 10.0 ** round(math.log10(mid))
    return f if all(abs(r / f - 1) <= 0.03 for r in ratios) else None


# ── 자가진단 ─────────────────────────────────────────────────────
def selftest() -> int:
    ok = [True]

    def t(c, m):
        print(("  ok   " if c else "  FAIL ") + m)
        if not c:
            ok[0] = False

    print("── 금액 파싱 ──")
    for s, want in [("1,234", 1234.0), ("-1,234", -1234.0), ("(1,234)", -1234.0),
                    ("", None), ("-", None), (None, None), (1234, 1234.0),
                    (12.5, 12.5), ("abc", None), (True, None)]:
        t(_num(s) == want, f"{s!r} → {want}")

    print("\n── 기간 → 분기말 ──")
    for s, want in [("2026.06", "2026-06-30"), ("202606", "2026-06-30"),
                    ("2026/03", "2026-03-31"), ("2026-12-31", "2026-12-31"),
                    ("2026.05", None), ("이상한값", None), (None, None)]:
        t(q_end(s) == want, f"{s!r} → {want}")

    print("\n── 추정치 표시 (제일 위험한 부분) ──")
    for s in ["2026.09(E)", "2026.09 (E)", "2026.09E", "추정", "컨센서스", "전망치"]:
        t(is_estimate(s) is True, f"{s!r} 는 추정치로 본다")
    for s in ["2026.09", "202609", "매출액", ""]:
        t(is_estimate(s) is False, f"{s!r} 는 실적으로 본다")

    print("\n── 트리 모양을 가정하지 않는가 ──")
    # 같은 내용을 세 가지 다른 중첩으로 넣어도 똑같이 읽혀야 한다
    shapes = [
        {"financeInfo": {"rowList": [
            {"title": "매출액", "columns": {"202603": "100", "202606": "150"}},
            {"title": "영업이익", "columns": {"202603": "10", "202606": "16"}}]}},
        {"a": {"b": {"c": [
            {"name": "매출액", "values": {"2026.03": 100, "2026.06": 150}},
            {"name": "영업이익", "values": {"2026.03": 10, "2026.06": 16}}]}}},
        {"rows": [
            {"accountName": "매출액",
             "data": [{"key": "202603", "value": "100"}, {"key": "202606", "value": "150"}]},
            {"accountName": "영업이익",
             "data": [{"key": "202603", "value": "10"}, {"key": "202606", "value": "16"}]}]},
    ]
    for i, js in enumerate(shapes, 1):
        qs = quarters("005930", today=date(2026, 8, 8), js=js, log=lambda *a: None)
        got = {e: (r, o) for e, r, o in qs}
        t(got.get("2026-06-30") == (150.0, 16.0),
          f"중첩 모양 {i} 에서 2분기를 읽는다 ({got.get('2026-06-30')})")

    print("\n── 추정치를 실적으로 먹지 않는가 ──")
    js = {"rowList": [
        {"title": "매출액", "columns": {"202603": "100", "202606": "150",
                                       "202609(E)": "200", "202612(E)": "220"}},
        {"title": "영업이익", "columns": {"202603": "10", "202606": "16",
                                        "202609(E)": "30", "202612(E)": "35"}}]}
    qs = quarters("005930", today=date(2026, 8, 8), js=js, log=lambda *a: None)
    ends = [e for e, _, _ in qs]
    t("2026-09-30" not in ends, f"(E) 표시된 기간은 안 들어온다 ({ends})")
    t(ends == ["2026-03-31", "2026-06-30"], f"실적만 남는다 ({ends})")

    # 표시가 없어도 아직 안 끝난 분기는 실적일 수 없다
    js2 = {"rowList": [
        {"title": "매출액", "columns": {"202606": "150", "202609": "200"}},
        {"title": "영업이익", "columns": {"202606": "16", "202609": "30"}}]}
    ends2 = [e for e, _, _ in quarters("005930", today=date(2026, 8, 8), js=js2,
                                       log=lambda *a: None)]
    t(ends2 == ["2026-06-30"], f"표시가 없어도 미래 분기는 버린다 ({ends2})")

    print("\n── 이상값 ──")
    js3 = {"rowList": [{"title": "매출액", "columns": {"202603": "-50", "202606": "150"}},
                       {"title": "영업이익", "columns": {"202603": "10", "202606": "16"}}]}
    e3 = [e for e, _, _ in quarters("005930", today=date(2026, 8, 8), js=js3,
                                    log=lambda *a: None)]
    t("2026-03-31" not in e3, f"매출이 음수인 분기는 버린다 ({e3})")

    t(quarters("005930", today=date(2026, 8, 8), js={}, log=lambda *a: None) == [],
      "빈 응답이면 빈 목록 — 지어내지 않는다")
    t(quarters("005930", today=date(2026, 8, 8), js={"rowList": [
        {"title": "당기순이익", "columns": {"202606": "99"}}]},
        log=lambda *a: None) == [], "매출·영익이 없으면 빈 목록")

    print("\n── 확정 위에 잠정 얹기 (실측값으로) ──")
    # 아래 숫자는 지어낸 게 아니라 Actions 프로브에서 실제로 받은 005930 값이다.
    #   DART   원    · 최신 2026-03-31 (1분기까지)
    #   네이버 억원  · 최신 2026-06-30 (2분기 — 우리가 못 보던 그 분기)
    # 두 소스가 정확히 1e8 배 차이 난다. 그대로 붙이면 매출이 1억 배가 된다.
    D = [("2025-09-30", 86_061_700_000_000.0, 12_166_100_000_000.0),
         ("2025-12-31", 93_837_371_000_000.0, 20_073_660_000_000.0),
         ("2026-03-31", 133_873_444_000_000.0, 57_232_797_000_000.0)]
    N = [("2025-09-30", 860_617.0, 121_661.0),
         ("2025-12-31", 938_374.0, 200_737.0),
         ("2026-03-31", 1_338_734.0, 572_328.0),
         ("2026-06-30", 1_738_644.0, 850_494.0)]

    out, n = splice(D, N, log=lambda *a: None)
    t(n == 1, f"잠정 2분기 하나를 얹는다 (얹은 수 {n})")
    t([e for e, _, _ in out][-1] == "2026-06-30", f"최신이 2분기가 된다 ({[e for e,_,_ in out][-1]})")
    got = out[-1][1]
    t(abs(got - 173_864_400_000_000.0) / 173_864_400_000_000.0 < 0.01,
      f"얹은 값이 DART 단위(원)로 보정된다 ({got:,.0f})")
    t(out[2] == D[2], "겹치는 분기는 확정(DART)이 이긴다")
    # 1억 배 그대로 들어가면 매출이 173조가 아니라 1,738,644 원이 된다
    t(got > 1e14, f"보정을 빠뜨려 억원이 그대로 들어가지 않는다 ({got:,.0f})")

    # 같은 단위끼리도 당연히 붙는다
    D2 = [("2025-12-31", 100.0, 10.0), ("2026-03-31", 110.0, 12.0)]
    N2 = [("2025-12-31", 100.0, 10.0), ("2026-03-31", 110.0, 12.0),
          ("2026-06-30", 150.0, 16.0)]
    out2, n2 = splice(D2, N2, log=lambda *a: None)
    t(n2 == 1 and out2[-1] == ("2026-06-30", 150.0, 16.0),
      f"단위가 같으면 그대로 얹는다 ({out2[-1]})")

    print("\n── 붙이면 안 되는 경우 ──")
    # 어중간한 배수 = 단위 문제가 아니라 계정 정의가 다른 것
    N3 = [(e, r * 1.4, o * 1.4) for e, r, o in N2]
    t(splice(D2, N3, log=lambda *a: None)[1] == 0, "1.4배는 단위가 아니므로 안 붙인다")
    # 배수가 분기마다 들쭉날쭉해도 안 된다
    N4 = [("2025-12-31", 100.0, 10.0), ("2026-03-31", 200.0, 12.0),
          ("2026-06-30", 150.0, 16.0)]
    t(splice(D2, N4, log=lambda *a: None)[1] == 0,
      "겹치는 분기 비율이 일정하지 않으면 안 붙인다")
    t(splice(D2, [("2026-03-31", 110.0, 12.0), ("2026-06-30", 150.0, 16.0)],
             log=lambda *a: None)[1] == 0, "대조할 분기가 1개뿐이면 우연일 수 있어 안 붙인다")
    t(splice(D2, [("2026-06-30", 150.0, 16.0)], log=lambda *a: None)[1] == 0,
      "겹치는 분기가 없으면 안 붙인다")
    t(splice(D2, [], log=lambda *a: None) == (D2, 0), "네이버가 비면 확정 그대로")
    t(splice([], N2, log=lambda *a: None) == ([], 0),
      "확정이 없으면 잠정만으로 시작하지 않는다(대조 기준이 없다)")
    t(splice(D2, [("2025-12-31", 100.0, 10.0)], log=lambda *a: None)[1] == 0,
      "네이버가 더 최근 분기를 못 주면 얹을 게 없다")

    # 한글 종목명
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        c = os.path.join(td, "n.json")
        calls = []
        def fake(url):
            code = url.split("/")[-2]
            calls.append(code)
            if code == "000002":
                raise OSError("막힘")
            return {"itemCode": code, "stockName": "이름" + code[-1]}
        q = dict(cache=c, get=fake, log=lambda *a: None)
        ko = names(["000001", "000002"], today=date(2026, 1, 1), **q)
        t(ko == {"000001": "이름1"}, "못 받은 이름은 비워 두고 계속한다")
        calls.clear()
        names(["000001"], today=date(2026, 1, 20), **q)
        t(not calls, "한 달 안에는 다시 묻지 않는다")
        names(["000001"], today=date(2026, 2, 5), **q)
        t(calls == ["000001"], "한 달이 지나면 사명 변경을 확인한다")
        calls.clear()
        def down(url):
            calls.append(url)
            raise OSError("막힘")
        ko = names([f"{i:06d}" for i in range(1, 60)], cache=c, get=down, today=date(2026, 5, 1),
                   log=lambda *a: None)
        t(len(calls) == 5 and ko == {"000001": "이름1"}, "막히면 5번에서 멈추고 아는 이름을 쓴다")
        ms = [{"tk": "000001.KS", "nm": "One Co."}, {"tk": "000009.KQ", "nm": "Nine Co."}]
        put_names(ms, ko); put_names(ms, ko)
        t(ms == [{"tk": "000001.KS", "nm": "이름1", "en": "One Co."}, {"tk": "000009.KQ", "nm": "Nine Co."}],
          "한글로 바꾸고 영문은 en 에 남긴다(두 번 돌려도 같다)")

    print("\n✅ 전부 통과" if ok[0] else "\n❌ 실패")
    return 0 if ok[0] else 1


def probe(code: str) -> int:
    """실제 응답을 그대로 찍는다.

    이 환경에서 네이버에 못 닿아 형태를 못 봤다. 파서를 믿기 전에
    Actions 에서 한 번 돌려 확인하는 용도다.
    """
    hit = None
    for ep in ENDPOINTS:
        url = ep.format(code=code)
        try:
            js = _get(url)
        except urllib.error.HTTPError as e:
            print(f"  {e.code}  {url}")
            continue
        except Exception as e:
            print(f"  ERR  {url}  ({type(e).__name__}: {e})")
            continue
        print(f"  200  {url}")
        if hit is None:
            hit = (url, js)

    if hit is None:
        print("\n살아있는 엔드포인트가 없습니다. ENDPOINTS 를 고쳐야 합니다.")
        return 1

    url, js = hit
    print(f"\n── 최상위 키 ({url}) ──")
    print(" ", list(js)[:30] if isinstance(js, dict) else type(js).__name__)

    print("\n── 계정명처럼 보이는 값이 어디에 있나 ──")
    names = {_norm(n) for n in REV_NAMES + OP_NAMES}
    seen = 0
    for d in walk(js):
        for k in ("title", "name", "accountName", "account_nm", "label", "key"):
            if _norm(d.get(k)) in names:
                print(f"  [{k}={d.get(k)!r}] 형제 키: {list(d)[:12]}")
                seen += 1
                break
        if seen >= 8:
            break
    if not seen:
        print("  ⚠️ 계정명을 못 찾았다. 아래 원문 일부를 보고 REV_NAMES/키 후보를 늘려야 한다.")
        print("  ", json.dumps(js, ensure_ascii=False)[:1500])

    print("\n── 파서가 뽑아낸 것 ──")
    found = _rows_by_account(js)
    for k, v in list(found.items())[:6]:
        print(f"  {k}: {dict(sorted(v.items())[-6:])}")

    print("\n── 최종 분기 목록 ──")
    qs = quarters(code, js=js)
    for e, r, o in qs[-8:]:
        print(f"    {e}  매출 {r!s:>16}  영익 {o!s:>14}")
    if not qs:
        print("    (없음)")
    else:
        print(f"\n  가장 최근 분기: {qs[-1][0]}  ← 이게 DART 보다 최신이면 잠정 구간을 메운 것")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--names" in sys.argv:
        sys.exit(apply_names())
    if "--probe" in sys.argv:
        i = sys.argv.index("--probe")
        sys.exit(probe(sys.argv[i + 1] if len(sys.argv) > i + 1 else "005930"))
    print(__doc__)
