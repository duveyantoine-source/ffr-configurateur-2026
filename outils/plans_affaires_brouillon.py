import re,glob,json,os
NUM=r"\d[\d.]*(?:,\d+)?"
def n(s):
    s=s.replace('.','') if re.search(r'\d\.\d{3}',s) else s
    return float(s.replace(',','.'))
out=[]
for f in sorted(glob.glob('txtall/*Plan*.txt')+glob.glob('txtall/*PLAN*.txt')):
    t=open(f).read()
    for page in t.split('\f'):
        m=re.search(r"Pos\. ([^,]+), Quantité: (\d+)",page)
        if not m: continue
        rec={"fichier":os.path.basename(f),"position":m.group(1).strip(),
             "PL":[n(x) for x in re.findall(r"PL\(90°\):\s*("+NUM+")",page)],
             "PLD":[n(x) for x in re.findall(r"PLD:\s*("+NUM+")",page)],
             "HP":[n(x) for x in re.findall(r"HP:\s*("+NUM+")mm",page)],
             "sans_seuil":"OHNE" in page and "SCHWELLE" in page}
        s=re.search(r"Série: (.+)",page); rec["serie"]=s.group(1).strip() if s else None
        if rec["PL"] or rec["PLD"]: out.append(rec)
json.dump(out,open('plans.json','w'),ensure_ascii=False,indent=1)
print(len(out))
# appariement avec positions
d=json.load(open('parsed.json'))
idx={}
for a in d:
    key=a['fichier'].split('__')[-2] if a['fichier'].count('__')>=2 else ''
    for p in a['positions']: idx.setdefault((os.path.basename(a['fichier']).split('__')[:-1].__str__(),p['position']),p)
rows=[]
for r in out:
    k=(r['fichier'].split('__')[:-1].__str__(),r['position'])
    p=idx.get(k)
    if not p: continue
    vts=[v for e in p['elements'] for v in e['vantaux']]
    rac=[e['params'].get('Raccord au sol') for e in p['elements'] if e['vantaux']]
    if not vts: continue
    Wv=max(v['L'] for v in vts); Hv=vts[0]['H']; tot=sum(v['L'] for v in vts)
    rows.append((p['serie'][:30], len(vts), rac, r['PL'], r['PLD'], Wv, tot, Hv,
                 [round(Wv-x) for x in r['PL']], [round(tot-x) for x in r['PL']], [round(Hv-x) for x in r['PLD']], r['position'], r['fichier'][:40]))
for x in rows: print(x)
