"""야후가 미국 종목의 실적 발표일을 주는가 — SEC 날짜(tree.json 의 ir.date)와 대조한다. 임시."""
import json, time, collections, logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, date
import yfinance as yf
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
D = json.load(open("data/tree.json"))
ms = [m for s in D["subs"] for m in s["members"]]
def one(m):
    t, o = yf.Ticker(m["tk"]), {"tk": m["tk"], "q": m.get("q_end"), "sec": (m.get("ir") or {}).get("date")}
    for k, f in (("dates", lambda: [[str(i)[:16], None if r["Reported EPS"] != r["Reported EPS"] else r["Reported EPS"]]
                                    for i, r in t.get_earnings_dates(limit=8).iterrows()]),
                 ("info", lambda: {x: str(datetime.fromtimestamp(t.info[x], timezone.utc))[:16]
                                   for x in ("earningsTimestamp", "earningsTimestampStart", "earningsCallTimestampStart") if t.info.get(x)}),
                 ("fil", lambda: [[str(x.get("date")), x.get("type"), (x.get("title") or "")[:40], list((x.get("exhibits") or {}))[:4]]
                                  for x in (t.sec_filings or []) if x.get("type") == "8-K"][:12])):
        s = time.time()
        try: o[k] = f()
        except Exception as e: o[k] = None; o[k + "_err"] = f"{type(e).__name__}: {e}"[:120]
        o[k + "_s"] = round(time.time() - s, 1)
    return o
t0 = time.time()
with ThreadPoolExecutor(4) as ex:
    out = list(ex.map(one, ms))
print("총", len(out), round(time.time() - t0), "초")
for k in ("dates", "info", "fil"):
    print(k, "받음", sum(bool(o[k]) for o in out), collections.Counter(o.get(k + "_err", "")[:70] for o in out).most_common(4))
for o in out: print("ROW " + json.dumps(o, ensure_ascii=False))
