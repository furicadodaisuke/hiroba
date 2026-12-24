#!/usr/bin/env python3
"""米原市公式サイトから、審議会・委員会・市議会など傍聴できる会議の今後の開催予定を集める。

使い方: python3 maibara_meetings.py [出力フォルダ] [前回のevents.json]
出力: events.json / maibara_meetings.html / maibara_meetings.jpg / new_events.json
"""
import json, re, sys, os, datetime as dt, html, concurrent.futures as cf
import requests
from bs4 import BeautifulSoup

BASE = "https://www.city.maibara.lg.jp"
JST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(JST).date()
TOP_DIRS = ["/soshiki/", "/kurashi/", "/kosodate_kyoiku/", "/kenko/", "/kanko/",
            "/sangyo/", "/shisei/", "/topics/"]
MEETING_RE = re.compile(r"審議会|委員会|協議会|会議|懇話会|懇談会|審査会|検討会|部会|総会|本会議")
OPEN_RE = re.compile(r"傍聴|公開")
WEEK = "月火水木金土日"

S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (maibara meeting schedule collector)"


def get(url, kind="text"):
    for _ in range(3):
        try:
            r = S.get(url if url.startswith("http") else BASE + url, timeout=30)
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r.json() if kind == "json" else r.text
            if r.status_code == 404:
                return None
        except Exception:
            pass
    return None


# ---------------------------------------------------------------- crawl
def crawl_pages():
    seen, pages, queue = set(), {}, [d + "index.html" for d in TOP_DIRS]

    def walk(arr, out_q):
        for x in arr:
            u = x["url"].replace(BASE, "")
            if x.get("is_category_index"):
                if u.endswith("index.html") and u not in seen:
                    out_q.append(u)
                walk(x.get("child_pages") or [], out_q)
            elif x["url"].startswith(BASE):
                old = pages.get(x["page_no"])
                if not old or ("/soshiki/" in x["url"] and "/soshiki/" not in old["url"]):
                    pages[x["page_no"]] = x

    with cf.ThreadPoolExecutor(8) as ex:
        while queue:
            batch = [u for u in dict.fromkeys(queue) if u not in seen]
            queue = []
            for u in batch:
                seen.add(u)
            for res in ex.map(lambda u: get(u[:-len("index.html")] + "index.tree.json", "json"), batch):
                if res:
                    walk(res, queue)
    return list(pages.values())


def page_text(h):
    soup = BeautifulSoup(h, "html.parser")
    for t in soup(["script", "style"]):
        t.decompose()
    art = soup.find("article") or soup.body or soup
    title = (soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else "")
    return title, re.sub(r"\s+", " ", art.get_text(" ")), art


# ---------------------------------------------------------------- dates
DATE_RE = re.compile(
    r"(?:(令和)\s*(\d+|元)\s*年|(20\d\d)\s*年)?\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*"
    r"(?:[（(]\s*([月火水木金土日])[^）)]*[）)])?")
TIME_RE = re.compile(r"^\s*(午前|午後)?\s*(\d{1,2})\s*(?:時\s*(\d{1,2})?\s*分?|[:：]\s*(\d{2}))")


def to_date(m, ref_year=None):
    if m.group(1):
        y = 2018 + (1 if m.group(2) == "元" else int(m.group(2)))
    elif m.group(3):
        y = int(m.group(3))
    elif ref_year:
        y = ref_year
    else:
        return None
    try:
        return dt.date(y, int(m.group(4)), int(m.group(5)))
    except ValueError:
        return None


def parse_time(s):
    m = TIME_RE.match(s)
    if not m:
        return ""
    h = int(m.group(2)); mi = int(m.group(3) or m.group(4) or 0)
    if m.group(1) == "午後" and h < 12:
        h += 12
    return f"{h}:{mi:02d}"


def after(txt, pos, labels, n=120):
    seg = txt[pos:pos + 400]
    m = re.search(r"(?:" + labels + r")\s*[：:]?\s*", seg)
    if not m:
        return ""
    v = seg[m.end():]
    v = re.split(r"\s(?:場所|会場|内容|議題|案件|日時|会議の|傍聴|この記事|お問合せ|資料|次第|令和\d+年第|\d+[\.．]\s)", v)[0]
    return v.strip(" 　:：")[:n]


def dept_of(txt):
    m = re.search(r"この記事に関するお問合せ先\s*(?:本庁舎|山東支所|伊吹支所|近江支所)?\s*(.+?)電話[：:]\s*([\d\-－‐ｰー]+)", txt)
    if not m:
        return ""
    return m.group(1).strip().split(" ")[-1] + "（" + re.sub(r"[－‐ｰー]", "-", m.group(2)) + "）"


def bocho_of(txt):
    if re.search(r"会議の公開または非公開の別\s*非公開", txt):
        return "非公開"
    m = re.search(r"[^。]*傍聴を希望[^。]*。", txt)
    note = m.group(0).strip() if m else ""
    note = re.sub(r"^.*?(傍聴を希望)", r"\1", note)
    status = "公開（原則）" if "原則" in txt[:].split("この記事")[0] and "公開" in txt else "公開"
    return status + ("／" + note if note else "")


def extract_page_events(p, h):
    title, txt, _ = page_text(h)
    title = title or p["page_name"]
    if not OPEN_RE.search(txt):
        return []
    evs = []
    for m in DATE_RE.finditer(txt):
        d = to_date(m)
        if not d or d < TODAY or d > TODAY + dt.timedelta(days=200):
            continue
        before = txt[max(0, m.start() - 45):m.start()]
        rest = txt[m.end():m.end() + 30]
        if not re.search(r"(日時|開催日|と\s*き)\s*[：:]?\s*$", before):
            continue
        if re.match(r"\s*(?:午前|午後)?[\d:：時分\s]*(?:から|～|~|－|-)?\s*(?:令和|\d+月)[^。]{0,15}まで", rest):
            continue  # 期間の表記
        # 会議名: 直前に「第N回〇〇会」があれば使う
        nm = re.search(r"((?:令和\d+年(?:度)?)?\s*第\s*\d+\s*回\s*[^\s。]{0,30}?(?:" + MEETING_RE.pattern + r"))[^。]{0,12}$", before)
        name = title
        if nm and MEETING_RE.search(nm.group(1)):
            cand = nm.group(1).strip()
            name = cand if len(cand) >= 8 or title in cand else f"{title}（{cand}）"
        if not MEETING_RE.search(name + " " + p["page_name"]):
            continue
        name = re.sub(r"(を開催します|の開催について|の開催案内|を開催します！)$", "", name)
        evs.append({
            "date": d.isoformat(),
            "time": parse_time(rest),
            "name": name,
            "place": after(txt, m.end(), "場所|会場|開催場所"),
            "agenda": after(txt, m.end(), "内容|議題|案件|主な議題等", 200),
            "bocho": bocho_of(txt),
            "dept": dept_of(txt),
            "url": p["url"],
            "kind": "審議会等",
        })
    return evs


# ---------------------------------------------------------------- public comment
PC_TITLE = re.compile(r"パブリックコメント|パブコメ|意見募集|意見を募集|市民意見|意見公募")


def extract_pubcomment(p, h):
    title, txt, _ = page_text(h)
    title = title or p["page_name"]
    if not PC_TITLE.search(title) or re.search(r"結果", title):
        return None
    ds = []
    for m in re.finditer(r"(?:募集期間|実施期間|提出期間|受付期間|期間)\s*[：:]?\s*(?:は\s*)?", txt):
        seg = txt[m.end():m.end() + 160]
        if not re.match(r"\s*(?:令和|20\d\d)", seg):
            continue
        ds = []
        for x in DATE_RE.finditer(seg):
            d = to_date(x, ds[0].year if ds else None)
            if d and ds and d < ds[0]:
                d = d.replace(year=d.year + 1)
            if d:
                ds.append(d)
        if len(ds) >= 2:
            break
    if len(ds) < 2:
        return None
    start, end = ds[0], ds[1]
    if end < TODAY:
        return None
    name = re.sub(r"[（(]\s*(パブリックコメント|市民意見)\s*[）)]", "", title)
    name = re.sub(r"\s*(の|に関する|についての|について|への)?\s*(パブリックコメント|意見募集|市民意見|意見公募|ご?意見)?\s*(を|の)?\s*(募集|実施)(します|しています|中)?[!！]?$", "", name)
    name = re.sub(r"\s*(の|に関する|についての|について)?\s*(パブリックコメント|意見募集)$", "", name).strip()
    name = re.sub(r"(について|に関して|に関する|の)?[、,，\s]*$", "", name) or title
    return {"name": name, "title": title, "start": start.isoformat(), "end": end.isoformat(),
            "dept": dept_of(txt), "url": p["url"], "kind": "パブリックコメント"}


# ---------------------------------------------------------------- council
COUNCIL_OPEN = re.compile(r"本会議|常任委員会|特別委員会|分科会")


def council_bocho(name):
    if COUNCIL_OPEN.search(name):
        return "可（受付簿に住所・氏名を記入）"
    return "要確認（議会事務局 0749-53-5134）"


def parse_council_table(url, year):
    h = get(url)
    if not h:
        return []
    soup = BeautifulSoup(h, "html.parser")
    evs = []
    for tr in soup.select("article table tr, table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        if len(cells) < 3:
            continue
        m = DATE_RE.search(cells[0])
        if not m:
            continue
        d = to_date(m, year)
        if not d or d < TODAY:
            continue
        if len(cells) >= 5 and re.fullmatch(r"[月火水木金土日]曜日?", cells[1]):
            name, tm, place = cells[2], cells[3], cells[4]
        else:  # 期日 / 委員会等 / 場所 / 開催時間
            name, place, tm = cells[1], cells[2], cells[3] if len(cells) > 3 else ""
        evs.append({
            "date": d.isoformat(), "time": parse_time(tm) or tm, "name": "【市議会】" + name,
            "place": (("本庁舎5階 " if re.fullmatch(r"第\d委員会室|議場", place.strip()) else "") + re.sub(r"米原市役所本庁舎\s*", "本庁舎", place)), "agenda": "",
            "bocho": council_bocho(name), "dept": "米原市議会事務局（0749-53-5134）",
            "url": url, "kind": "市議会",
        })
    return evs


def council_events():
    evs = []
    reiwa = TODAY.year - 2018
    for r in (reiwa, reiwa + 1):
        tree = get(f"/soshiki/gikai/gikai/kaiginittei/teireikai/R{r}/index.tree.json", "json") or []
        for sess in tree:
            sub = get(sess["url"].replace(BASE, "").replace("index.html", "index.tree.json"), "json") or []
            for pg in sub:
                if pg["page_name"].endswith("日程"):
                    evs += parse_council_table(pg["url"], 2018 + r)
    hk = get("/soshiki/gikai/gikai/kaiginittei/heikaichu/index.tree.json", "json") or []
    for pg in hk:
        m = re.search(r"令和(\d+)年", pg["page_name"])
        if m and int(m.group(1)) in (reiwa, reiwa + 1):
            evs += parse_council_table(pg["url"], 2018 + int(m.group(1)))
    return evs


# ---------------------------------------------------------------- main
def collect():
    pages = crawl_pages()
    since = (TODAY - dt.timedelta(days=270)).isoformat()
    cands = [p for p in pages if p["publish_datetime"][:10] >= since]
    events, pcs = [], {}

    def work(p):
        h = get(p["url"])
        return (extract_page_events(p, h), extract_pubcomment(p, h)) if h else ([], None)

    with cf.ThreadPoolExecutor(8) as ex:
        for evs, pc in ex.map(work, cands):
            events += evs
            if pc:
                k = re.sub(r"\s", "", pc["name"])
                if k not in pcs or "/public_comment/" in pc["url"]:
                    pcs[k] = pc
    events += council_events()
    # 重複除去（同じ日時・同じ会議名は1件に）
    uniq = {}
    for e in events:
        k = (e["date"], e["time"], re.sub(r"\s", "", e["name"]))
        if k not in uniq or ("/soshiki/" in e["url"] and "/soshiki/" not in uniq[k]["url"]):
            uniq[k] = e
    for e in uniq.values():
        e["place"] = re.sub(r"[（(]米原市[^）)]*番地[）)]", "", e["place"]).replace("米原市役所本庁舎", "本庁舎").replace("米原市役所 ", "本庁舎 ").replace("米原市役所", "本庁舎").strip()
    events = sorted(uniq.values(), key=lambda e: (e["date"], tkey(e["time"]), e["name"]))
    pubcomments = sorted(pcs.values(), key=lambda x: (x["end"], x["name"]))
    return events, pubcomments, len(pages), len(cands)


def tkey(t):
    m = re.match(r"(\d+):(\d+)", t or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else 9999


def key(e):
    return f'{e["date"]}|{e["time"]}|{re.sub(r"[\s【】]", "", e["name"])}'


def jdate(iso):
    d = dt.date.fromisoformat(iso)
    s = f"{d.month}月{d.day}日（{WEEK[d.weekday()]}）"
    return (f"令和{d.year - 2018}年" if d.year != TODAY.year else "") + s


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    prev_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(out, "events.json")
    os.makedirs(out, exist_ok=True)
    prev, prev_pc, had_prev = [], [], False
    if os.path.exists(prev_path):
        try:
            pj = json.load(open(prev_path, encoding="utf-8"))
            prev, prev_pc, had_prev = pj.get("events", []), pj.get("pubcomments"), True
        except Exception:
            pass
    events, pubcomments, npages, ncands = collect()
    prev_keys = {key(e) for e in prev}
    new = [e for e in events if key(e) not in prev_keys] if had_prev else []
    new_keys = {key(n) for n in new}
    for e in events:
        e["new"] = key(e) in new_keys
        e["date_label"] = jdate(e["date"])
    # 前回のファイルにパブコメ欄がなければ（初回）新着扱いしない
    pk = {re.sub(r"\s", "", x["name"]) for x in (prev_pc or [])}
    for x in pubcomments:
        x["new"] = prev_pc is not None and re.sub(r"\s", "", x["name"]) not in pk
        x["period_label"] = jdate(x["start"]) + "〜" + jdate(x["end"])
        x["days_left"] = (dt.date.fromisoformat(x["end"]) - TODAY).days
        x["upcoming"] = x["start"] > TODAY.isoformat()
        if x["new"]:
            new.append(x)
    data = {"generated": dt.datetime.now(JST).strftime("%Y-%m-%d %H:%M"), "today": TODAY.isoformat(),
            "pages": npages, "scanned": ncands, "events": events, "pubcomments": pubcomments}
    json.dump(data, open(os.path.join(out, "events.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(new, open(os.path.join(out, "new_events.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from render import render_all
    render_all(data, out)
    print(f"pages={npages} scanned={ncands} events={len(events)} pubcomments={len(pubcomments)} new={len(new)}")
    for x in pubcomments:
        print(("★" if x["new"] else " "), "PC", x["start"], "-", x["end"], x["name"], "|", x["dept"])
    for e in events:
        print(("★" if e["new"] else " "), e["date"], e["time"], e["name"], "|", e["place"], "|", e["bocho"][:20])


if __name__ == "__main__":
    main()
