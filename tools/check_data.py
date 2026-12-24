"""データのファイルを公開前に確かめる。問題があれば内容を表示して終了コード1で終わる。"""
import json, datetime as dt, sys
bad = []
def day(v, w, empty=True):
    if not v and empty: return
    try: dt.date.fromisoformat(v)
    except Exception: bad.append(f"{w}: 日付が正しくない {v!r}")
def cats(v, w):
    if not v or set(v) - set("kcwnbs"): bad.append(f"{w}: 分野が正しくない {v!r}")
def url(v, w):
    if not str(v).startswith(("https://", "http://")): bad.append(f"{w}: URLが正しくない {v!r}")
def need(x, ks, w):
    for k in ks:
        if k not in x: bad.append(f"{w}: {k} がない")
e = json.load(open("events.json", encoding="utf-8")); day(e["checked"], "events", False)
for x in e["events"]:
    w = "イベント " + x.get("title", "?"); need(x, "title org by cat date end time place dead detail url".split(), w)
    day(x.get("date"), w, False); day(x.get("end"), w); day(x.get("dead"), w); cats(x.get("cat"), w); url(x.get("url"), w)
    if x.get("by") not in ("g", "m", "t"): bad.append(w + ": by が正しくない")
    if x.get("end") and x["end"] < x["date"]: bad.append(w + ": 終了日が開始日より前")
for x in e["recurring"]: need(x, "title cat when url".split(), "定例 " + x.get("title", "?"))
v = json.load(open("volunteer.json", encoding="utf-8")); day(v["checked"], "volunteer", False)
for x in v["volunteers"]:
    w = "ボランティア " + x.get("title", "?"); need(x, "title org cat detail url".split(), w); cats(x.get("cat"), w); url(x.get("url"), w); day(x.get("date"), w); day(x.get("dead"), w)
g = json.load(open("grants.json", encoding="utf-8")); day(g["checked"], "grants", False); day(g["cityAsOf"], "grants", False)
for x in g["grants"]:
    w = "助成金 " + x.get("name", "?"); need(x, "name org area cats amount who end note url".split(), w); day(x.get("end"), w); cats(x.get("cats"), w); url(x.get("url"), w)
    if x.get("area") not in ("s", "z"): bad.append(w + ": area が正しくない")
for x in g["city"]: need(x, "name desc open dept tel target".split(), "市の補助金 " + x.get("name", "?"))
print("\n".join(bad) if bad else f"問題なし イベント{len(e['events'])} ボランティア{len(v['volunteers'])} 助成金{len(g['grants'])}")
sys.exit(bool(bad))
