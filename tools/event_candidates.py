"""米原市公式サイトの新しいページから、これからの日付が書かれたものを拾い、イベントの候補として cand.json に出す。
候補には手続きの案内なども混ざるので、催しかどうかは人かAIが見て選ぶ。使い方: python3 tools/event_candidates.py
"""
import os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import maibara_meetings as M,json,re,datetime as dt,concurrent.futures as cf
ps=M.crawl_pages()
cut=(M.TODAY-dt.timedelta(days=170)).isoformat()
c=[p for p in ps if p['publish_datetime'][:10]>=cut]
print(len(ps),len(c))
NG=re.compile('入札|プロポーザル|会計年度|職員採用|議会|審議会|委員会|パブリックコメント|売払|落札|募集要項|工事|予防接種|様式|届出|補助金|統計')
def f(p):
    h=M.get(p['url'])
    if not h: return
    t,x,_=M.page_text(h); t=t or p['page_name']
    if NG.search(t): return
    body=x.split('この記事に関するお問合せ')[0]
    out=[]
    ry=int(p['publish_datetime'][:4])
    for m in M.DATE_RE.finditer(body):
        d=M.to_date(m)
        if not d:
            for y in(ry,ry+1):
                try:q=dt.date(y,int(m.group(4)),int(m.group(5)))
                except: continue
                if m.group(6) and '月火水木金土日'[q.weekday()]==m.group(6): d=q
        if d and M.TODAY<=d<=M.TODAY+dt.timedelta(days=200): out.append((d.isoformat(),body[max(0,m.start()-25):m.end()+45]))
    if out: return dict(t=t,u=p['url'],p=p['publish_datetime'][:10],o=out,b=body[:2500],dept=M.dept_of(x))
with cf.ThreadPoolExecutor(8) as ex: r=[x for x in ex.map(f,c) if x]
json.dump(r,open('cand.json','w'),ensure_ascii=False)
for x in r: print('\n#',x['t'],x['p'],x['u'].replace(M.BASE,''));[print('  ',o[0],o[1]) for o in x['o'][:3]]
for p in ps:
    if re.search('広報まいばら',p['page_name']) and p['publish_datetime'][:10]>=(M.TODAY-dt.timedelta(days=45)).isoformat(): print('広報',p['page_name'],p['url'])
