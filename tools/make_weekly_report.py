"""Build the Weekly Network Report from a saved AVILA Roll scenario.

    python tools/make_weekly_report.py path/to/AVILA_Roll_BRS_2026-12-02.json [out.html] [--regions NFL,SFL]

Writes one self-contained HTML file: for each sub-region, a summary table (real and forecast demand by
product and channel, inventory at four dates), one US Letter page per plant (inventory, production,
rail out, demand) and one page for its terminals (arrivals, inventory and demand).
The left of every chart is real (last 7 days), the right is the saved simulation (next 14 days),
so save the scenario after running the simulation. The report date is the scenario's export date.
NEVER commit the scenario or the report: both hold plant data and the repo is public. By default the
report is written next to the scenario file.
"""
import argparse,collections,datetime as dt,json,os,re,sys
ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('scenario'); ap.add_argument('out',nargs='?'); ap.add_argument('--regions',default='NFL,SFL',help='sub-region names, comma separated')
ap.add_argument('--fragment',action='store_true',help='write the page body only, without the <html> wrapper')
A=ap.parse_args(); src=A.scenario
P=json.load(open(src,encoding='utf-8'));DB=P['DB'];SR=P['simResults']
D0=dt.date.fromisoformat(P['simCfg']['start_date']); ASOF=dt.date.fromisoformat(P['_exported'][:10])
idx=lambda d:(d-D0).days
NOW=idx(ASOF)-1; W0=NOW-6; W1=NOW+14          # 7 real points (EOD), then 14 forecast days
IDX=list(range(W0,W1+1)); K=len(IDX); NK=6
date=lambda i:D0+dt.timedelta(days=i)
NWD={n['date'] for n in DB.get('non_working_days',[])}
offday=lambda i:date(i).weekday()>=5 or date(i).isoformat() in NWD
MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];DOW=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
dlab=lambda i:f"{date(i).day} {MON[date(i).month-1]}"
EL={e['id']:e for e in DB['elements']}; FAC={f['id']:f for f in DB['facilities']}; FN={f['name']:f['id'] for f in DB['facilities']}
PR={p['id']:p for p in DB['products']}
facof=lambda e:e.get('assigned_facility_id') or e.get('facility_id')
active=lambda e:e.get('is_active') is not False
SUB={x['id']:x['name'] for x in DB['sub_regions']}
REGIONS=[r.strip() for r in A.regions.split(',') if r.strip()]
OWN={f['name'] for f in DB['facilities'] if f['type']=='plant' and SUB.get(f.get('sub_region_id')) in REGIONS}
def plabel(pid):
    """Product name as printed: the plant prefix is dropped for the region's own plants, '/BLK' always."""
    n=PR.get(pid,{}).get('name',pid or '?'); m=re.match(r'^([A-Z]{2,4})_(.+)$',n)
    if m and m.group(1) in OWN: n=m.group(2)
    return 'Clinker' if n=='CLK' else n.replace('/BLK','')
PALETTE=['ilx','spc','il8','c4']; COLMAP={}
def col(pid):
    """Chart colour of a product: fixed for clinker and packed, otherwise handed out in first-seen order per region."""
    cat=PR.get(pid,{}).get('category')
    if cat=='clinker': return 'var(--clk)'
    if cat=='cement_packed': return 'var(--opc)'
    if pid not in COLMAP: COLMAP[pid]=PALETTE[len(COLMAP)%len(PALETTE)]
    return 'var(--'+COLMAP[pid]+')'
hist=lambda name,eid,i:(SR.get(name,{}).get(eid) or [])[i] if i<len(SR.get(name,{}).get(eid) or []) else None
num=lambda v:float(v) if v not in(None,'') else 0.0
def silo_products(e):
    pr=e.get('props') or {}; ps=pr.get('products') or ([pr['product_id']] if pr.get('product_id') else [])
    return [str(x).split('=')[0] for x in ps]
REAL=collections.defaultdict(dict)
for r in sorted(DB['real_inventory_daily'],key=lambda r:r.get('updated_at') or ''): REAL[r['silo_id']][r['date'][:10]]=num(r['eod_volume_t'])
# demand points -> (facility, product, channel)
DPS=[]
for eid,d in SR['demandFill'].items():
    e=EL.get(eid)
    if not e or not active(e): continue
    parts=e['name'].split('/'); ch=parts[-1]
    pid=(d.get('products') or [None])[0]
    DPS.append({'id':eid,'fac':facof(e),'pid':pid,'ch':ch,'req':d['reqDaily'],'srv':d['servDaily'],'name':e['name']})
ALLDPS=[]   # every demand point, active or not: the summary table still shows what a closed channel shipped
for eid,d in SR['demandFill'].items():
    e=EL.get(eid)
    if e: ALLDPS.append({'fac':facof(e),'pid':(d.get('products') or [None])[0],'ch':e['name'].split('/')[-1],'req':d['reqDaily']})
g=lambda a,i:num(a[i]) if 0<=i<len(a) else 0.0
def wk_avg(rows,i0,i1):
    days=[i for i in range(i0,i1+1) if not offday(i)]
    return sum(sum(g(r['req'],i) for r in rows) for i in days)/max(1,len(days))
RAIL=[]
for m in DB['rail_movements']:
    if not m.get('departure_date') or num(m.get('wagon_count'))<=0: continue
    dep=idx(dt.date.fromisoformat(m['departure_date'][:10])); q=num(m.get('total_capacity_t')) or num(m.get('wagon_count'))*num(m.get('wagon_capacity_t'))
    RAIL.append({'from':m.get('from_facility_id'),'to':m.get('to_facility_id'),'pid':m.get('product_id'),'dep':dep,'arr':dep+int(num(m.get('transit_days'))),'q':q,'cars':int(num(m.get('wagon_count'))),'status':m.get('status') or ''})
VES=[]
for v in DB.get('vessel_calls',[]):
    for leg in (v.get('legs') or [v]):
        be=EL.get(leg.get('berth_element_id') or v.get('berth_element_id')); to=facof(be) if be else v.get('facility_id')
        if not leg.get('arrival_date') or num(leg.get('quantity_t'))<=0: continue
        VES.append({'to':to,'pid':v.get('product_id'),'arr':idx(dt.date.fromisoformat(leg['arrival_date'][:10])),'q':num(leg['quantity_t']),'name':v.get('name') or 'vessel','status':leg.get('status') or v.get('status') or ''})
STOP={}
for x in SR.get('stopEvents',[]): STOP[(x['element_id'],x['day']-1)]=(x.get('type') or '',x.get('cause') or '')
def inv_group(fid,pid,silos,label=None,packed=False):
    ser=[sum(num(hist('inventoryHistory',s['id'],i)) for s in silos) for i in IDX]
    cap=sum(num((s.get('props') or {}).get('max_capacity')) for s in silos)
    mn=sum(num((s.get('props') or {}).get('min_level')) if s['type']=='packed_silo' else num((s.get('props') or {}).get('critical_floor_pct'))/100*num((s.get('props') or {}).get('max_capacity')) for s in silos)
    pts=[]; last=None
    for s in silos:
        for d in REAL.get(s['id'],{}): last=max(last or d,d)
    for k,i in enumerate(IDX[:NK+1]):
        ds=date(i).isoformat(); got=[REAL[s['id']][ds] for s in silos if ds in REAL.get(s['id'],{})]
        if got: pts.append({'k':k,'v':round(sum(got)),'part':len(got)<len(silos)})
    rows=[d for d in DPS if d['fac']==fid and (d['pid'] in pid if isinstance(pid,list) else d['pid']==pid)]
    chan={}
    for ch in sorted({r['ch'] for r in rows},key=lambda c:({'INT':0,'EXT':1}.get(c,2),c)):
        rr=[r for r in rows if r['ch']==ch]
        if rr: chan[ch]=(wk_avg(rr,W0,NOW),wk_avg(rr,NOW+2,W1))
    short=[k for k,i in enumerate(IDX) if k>NK and sum(g(r['req'],i)-g(r['srv'],i) for r in rows)>0.5]
    uns=sum(max(0,g(r['req'],i)-g(r['srv'],i)) for r in rows for i in IDX[NK+1:])
    fc=ser[NK+1:]; low=min(fc); now=ser[NK]
    out7=[max(0,ser[k-1]-ser[k]) for k in range(NK+1,NK+8)]   # net draw only; refined by callers
    st='crit' if uns>0.5 else ('warn' if (mn>0 and low<mn) or (cap>0 and max(fc)>cap*1.001) else 'good')
    return {'label':label or plabel(pid if not isinstance(pid,list) else pid[0]),'col':col(pid if not isinstance(pid,list) else pid[0]),'cap':round(cap),'min':round(mn),'series':[round(v) for v in ser],
            'pts':pts,'lastReal':last,'chan':{k:[round(a),round(b)] for k,(a,b) in chan.items()},'short':short,'uns':round(uns),'now':round(now),'low':round(low),'lowK':NK+1+fc.index(low),
            'wk':round(ser[NK]-num(sum(num(hist('inventoryHistory',s['id'],NOW-7)) for s in silos))),'status':st,'over':cap>0 and max(fc)>cap*1.001,
            'dem7':round(sum(g(r['req'],i) for r in rows for i in range(NOW+1,NOW+8))),'demL7':round(sum(g(r['req'],i) for r in rows for i in range(W0,NOW+1))),'silos':[s['name'] for s in silos]}
def text(gp,extraL=None,extraR=None):
    L=[];R=[]
    for ch in gp['chan']:
        if max(gp['chan'][ch])>0: L.append(f"{ch} {gp['chan'][ch][0]:,}");R.append(f"{ch} {gp['chan'][ch][1]:,}")
    if extraL: L+=extraL;R+=extraR
    gp['txtL']=L or ['no demand'];gp['txtR']=R or ['no demand']
def cover(gp,daily_out):
    gp['cover']=round(gp['now']/daily_out,1) if daily_out>1 else None

# ───────── Plant page ─────────
def plant(fname):
    fid=FN[fname]; els=[e for e in DB['elements'] if facof(e)==fid and active(e)]
    silos=[e for e in els if e['type'] in('bulk_silo','packed_silo')]
    groups=collections.OrderedDict()
    for s in silos:
        ps=silo_products(s)
        if not ps: continue
        key='__packed__' if s['type']=='packed_silo' else ps[0]
        groups.setdefault(key,[]).append(s)
    order=sorted(groups,key=lambda k:(0 if PR.get(k,{}).get('category')=='clinker' else (2 if k=='__packed__' else 1),-sum(num((s.get('props') or {}).get('max_capacity')) for s in groups[k])))
    units=[e for e in els if e['type'] in('kiln','finish_mill','packing_plant')]
    units.sort(key=lambda e:({'kiln':0,'finish_mill':1,'packing_plant':2}[e['type']],e['name']))
    DOWN={'__down_repair__':'repair','__down_pm__':'pm','__down_inv__':'inv'}
    camp=collections.defaultdict(list)
    for c in DB['production_campaigns']: camp[c['element_id']].append(c)
    def cell(e,i):
        ds=date(i).isoformat(); down=None
        for c in camp[e['id']]:
            if c['product_id'] in DOWN and c['start_date'][:10]<=ds<=c['end_date'][:10]: down=DOWN[c['product_id']]
        for ev in DB['element_maintenance_events']:
            if ev['element_id']==e['id'] and ev.get('start_date') and ev['start_date'][:10]<=ds<=(ev.get('end_date') or ev['start_date'])[:10]: down=down or 'maint'
        if e['type']=='kiln': o=num(hist('kilnProdHistory',e['id'],i)); p=(e.get('props') or {}).get('output_product_id') or next((c['product_id'] for c in DB['element_product_capacities'] if c['element_id']==e['id']),None)
        elif e['type']=='finish_mill': o=num(hist('millOutputHistory',e['id'],i)); p=hist('millProductHistory',e['id'],i)
        else: o=num(hist('packOutputHistory',e['id'],i)); p=hist('packProductHistory',e['id'],i)
        if o<=0: p=None
        if o<=0 and not down and STOP.get((e['id'],i),('',''))[0]=='starved': down='starved'
        return {'p':p,'o':round(o),'d':down}
    U=[]
    for e in units:
        cells=[cell(e,i) for i in IDX]; caps=[num(c['capacity_tpd']) for c in DB['element_product_capacities'] if c['element_id']==e['id']]
        rated=max(caps) if caps else 0
        lastreal=max((r['date'][:10] for r in DB['real_production_daily'] if r['element_id']==e['id'] and num(r.get('volume_t'))>0),default=None)
        U.append({'name':e['name'],'type':e['type'],'cells':[{'s':(c['d'] if c['d'] and c['o']<=0 else (c['p'] or 'idle')),'pm':c['d'] if c['d'] and c['o']>0 else None,'o':c['o'],'lab':plabel(c['p']) if c['p'] else None,'col':col(c['p']) if c['p'] else None} for c in cells],
                  'real7':round(sum(c['o'] for c in cells[:NK+1])),'fc7':round(sum(c['o'] for c in cells[NK+1:NK+8])),'rated':rated,'util':(sum(c['o'] for c in cells[NK+1:NK+8])/(rated*7) if rated else None),'lastReal':lastreal})
    made=lambda pid,i:sum(num(hist('millOutputHistory',e['id'],i)) for e in units if e['type']=='finish_mill' and hist('millProductHistory',e['id'],i)==pid)
    kiln=lambda i:sum(num(hist('kilnProdHistory',e['id'],i)) for e in units if e['type']=='kiln')
    G=[]
    for key in order:
        ss=groups[key]
        if key=='__packed__':
            pids=sorted({p for s in ss for p in silo_products(s)}); gp=inv_group(fid,pids,ss,label='Packed (all)'); gp['col']='var(--opc)'; text(gp); 
            cover(gp,gp['dem7']/7)
        else:
            gp=inv_group(fid,key,ss)
            if PR.get(key,{}).get('category')=='clinker':
                inv=lambda i:sum(num(hist('inventoryHistory',s['id'],i)) for s in ss)
                feed=lambda i0,i1:sum(kiln(i)-(inv(i)-inv(i-1)) for i in range(i0,i1+1))/(i1-i0+1)
                kl=lambda i0,i1:sum(kiln(i) for i in range(i0,i1+1))/(i1-i0+1)
                gp['txtL']=[f"Kiln {round(kl(W0,NOW)):,}",f"Feed {round(feed(W0,NOW)):,}"];gp['txtR']=[f"Kiln {round(kl(NOW+1,W1)):,}",f"Feed {round(feed(NOW+1,W1)):,}"]
                cover(gp,feed(NOW+1,NOW+7)); gp['coverLabel']='d of mill feed'
            else:
                rl=lambda i0,i1:sum(m['q'] for m in RAIL if m['from']==fid and m['pid']==key and i0<=m['dep']<=i1)/(i1-i0+1)
                has=any(m['from']==fid and m['pid']==key for m in RAIL)
                text(gp,[f"Rail {round(rl(W0,NOW)):,}"] if has else None,[f"Rail {round(rl(NOW+1,W1)):,}"] if has else None)
                inv=lambda i:sum(num(hist('inventoryHistory',s['id'],i)) for s in ss)
                outd=sum(made(key,i)-(inv(i)-inv(i-1)) for i in range(NOW+1,NOW+8))/7
                cover(gp,outd)
        if max(gp['series'])>0 or gp['dem7']>0 or gp['demL7']>0: G.append(gp)
    dests=collections.OrderedDict()
    for m in sorted(RAIL,key=lambda m:m['dep']):
        if m['from']!=fid or not (W0<=m['dep']<=W1): continue
        d=dests.setdefault(m['to'],{'to':FAC[m['to']]['name'],'last':0,'next':0,'foll':0,'carsNext':0,'carsLast':0,'by':{},'deps':[]})
        w='last' if m['dep']<=NOW else ('next' if m['dep']<=NOW+7 else 'foll'); d[w]+=m['q']
        if w=='next': d['carsNext']+=m['cars']; d['by'][plabel(m['pid'])]=d['by'].get(plabel(m['pid']),0)+m['q']
        if w=='last': d['carsLast']+=m['cars']
        d['deps'].append({'k':m['dep']-W0,'q':round(m['q']),'cars':m['cars']})
    dests=sorted(dests.values(),key=lambda d:-d['next'])
    rows=[d for d in DPS if d['fac']==fid]; byp=collections.OrderedDict()
    for r in rows:
        b=byp.setdefault(r['pid'],{'label':plabel(r['pid']),'col':col(r['pid']) if PR.get(r['pid'],{}).get('category')!='cement_packed' else 'var(--opc)','next':0,'last':0,'int':0,'ext':0,'oth':0,'uns':0})
        n=sum(g(r['req'],i) for i in range(NOW+1,NOW+8)); b['next']+=n; b['last']+=sum(g(r['req'],i) for i in range(W0,NOW+1))
        b[{'INT':'int','EXT':'ext'}.get(r['ch'],'oth')]+=n; b['uns']+=sum(max(0,g(r['req'],i)-g(r['srv'],i)) for i in range(NOW+1,NOW+8))
    dem=[b for b in sorted(byp.values(),key=lambda b:-b['next']) if b['next']>0.5]; tot=sum(b['next'] for b in dem) or 1
    small=[b for b in dem if b['next']<0.03*tot and b['uns']<0.5]
    if len(small)>1:      # fold the tail into one row so the page keeps room for the charts
        dem=[b for b in dem if b not in small]+[{'label':f"Other ({len(small)} products)",'col':'var(--clk)',**{k:sum(b[k] for b in small) for k in('next','last','int','ext','oth','uns')}}]
    dem=[{k:(round(v) if isinstance(v,(int,float)) else v) for k,v in b.items()} for b in dem]
    clk=[x for x in G if x['col']=='var(--clk)']; cem=[x for x in G if x['col'] not in('var(--clk)','var(--opc)')]
    mills=[u for u in U if u['type']=='finish_mill']
    prodprev=sum(num(hist('millOutputHistory',e['id'],i)) for e in units if e['type']=='finish_mill' for i in range(W0-7,W0))
    k=[['Clinker stock',sum(x['now'] for x in clk),'t',sum(x['wk'] for x in clk),True,(f"{clk[0]['cover']} days of mill feed" if clk and clk[0]['cover'] else '')],
       ['Bulk cement stock',sum(x['now'] for x in cem),'t',sum(x['wk'] for x in cem),True,f"{len(cem)} products"],
       ['Cement made · last 7d',sum(u['real7'] for u in mills),'t',sum(u['real7'] for u in mills)-round(prodprev),True,f"next 7 d: {sum(u['fc7'] for u in mills):,} t"],
       ['Rail out · next 7d',round(sum(d['next'] for d in dests)),'t',round(sum(d['next'] for d in dests)-sum(d['last'] for d in dests)),None,f"{sum(d['carsNext'] for d in dests)} cars · last 7 d {sum(d['carsLast'] for d in dests)}"],
       ['Demand · next 7d',sum(b['next'] for b in dem),'t',sum(b['next'] for b in dem)-sum(b['last'] for b in dem),None,f"not served: {sum(b['uns'] for b in dem):,} t"]]
    stops=collections.OrderedDict(); ids={e['id']:e['name'] for e in units}
    for (eid,i),(typ,cause) in sorted(STOP.items(),key=lambda kv:kv[0][1]):
        if eid in ids and NOW<i<=W1: stops.setdefault(cause or typ,collections.OrderedDict()).setdefault(ids[eid],[]).append(i-W0)
    order_u=[e['name'] for e in units]
    stops=[{'cause':c,'units':sorted(v,key=order_u.index),'n':max(len(d) for d in v.values()),'first':min(d[0] for d in v.values())} for c,v in stops.items()]
    stops.sort(key=lambda x:min(order_u.index(u) for u in x['units']))
    if not dests: k[3]=['Unit-days stopped · 14d',sum(len(d) for c in [0] for (eid,i) in STOP if eid in ids and NOW<i<=W1 for d in [[1]]),'',None,None,f"{len(stops)} cause(s), from the simulation"]
    return {'name':fname,'desc':FAC[fid].get('notes') or '','inv':G,'units':U,'rail':dests,'dem':dem,'kpis':k,'stops':stops}

def terminal(fname):
    fid=FN[fname]; els=[e for e in DB['elements'] if facof(e)==fid and active(e)]
    groups=collections.OrderedDict()
    for s in [e for e in els if e['type'] in('bulk_silo','packed_silo')]:
        ps=silo_products(s)
        if ps: groups.setdefault(ps[0],[]).append(s)
    G=[]
    for pid,ss in sorted(groups.items(),key=lambda kv:-sum(num((s.get('props') or {}).get('max_capacity')) for s in kv[1])):
        gp=inv_group(fid,pid,ss); text(gp)
        unl=lambda i:sum(num(hist('siloUnloadHistory',s['id'],i)) for s in ss); inv=lambda i:sum(num(hist('inventoryHistory',s['id'],i)) for s in ss)
        cover(gp,sum(unl(i)-(inv(i)-inv(i-1)) for i in range(NOW+1,NOW+8))/7)
        gp['arr7']=round(sum(m['q'] for m in RAIL+VES if m['to']==fid and m['pid']==pid and NOW<m['arr']<=NOW+7))
        if max(gp['series'])>0 or gp['dem7']>0: G.append(gp)
    arr=[{'k':m['arr']-W0,'q':round(m['q']),'mode':'Rail','what':f"{m['cars']} cars from {FAC.get(m['from'],{}).get('name','?')}",'p':plabel(m['pid']),'col':col(m['pid'])} for m in RAIL if m['to']==fid and W0<=m['arr']<=W1]
    arr+=[{'k':v['arr']-W0,'q':round(v['q']),'mode':'Vessel','what':v['name']+(' · '+v['status'] if v['status'] else ''),'p':plabel(v['pid']),'col':col(v['pid'])} for v in VES if v['to']==fid and W0<=v['arr']<=W1]
    R={'crit':0,'warn':1,'good':2}
    return {'name':fname,'desc':FAC[fid].get('notes') or '','inv':G,'arr':arr,'status':min((x['status'] for x in G),key=lambda s:R[s]) if G else 'good',
            'stock':sum(x['now'] for x in G),'dem7':sum(x['dem7'] for x in G),'arr7':sum(x['arr7'] for x in G),'uns':sum(x['uns'] for x in G)}

def summary(fid):
    """Rows of the summary table for one facility: demand per product and channel, and the product's inventory."""
    mstart=idx(ASOF.replace(day=1)); mend=idx((ASOF.replace(day=28)+dt.timedelta(days=4)).replace(day=1))-1
    wds=[i for i in range(NOW,-1,-1) if not offday(i)]
    s30=wds[29] if len(wds)>=30 else 0; s10=wds[9] if len(wds)>=10 else 0
    nfwd=sum(1 for i in range(NOW+1,mend+1) if not offday(i)) or 1
    def met(rows):
        tot=lambda a,b:sum(g(r['req'],i) for r in rows for i in range(max(a,0),b+1))
        mtd=tot(mstart,NOW); f=tot(NOW+1,mend)
        return {'mtd':round(mtd),'r30':round(tot(NOW-29,NOW)),'wd30':round(tot(s30,NOW)/30),'wd10':round(tot(s10,NOW)/10),'tpd':round(f/nfwd),'eom':round(mtd+f)}
    silos=collections.OrderedDict()
    for e in DB['elements']:
        if facof(e)==fid and active(e) and e['type'] in('bulk_silo','packed_silo') and silo_products(e): silos.setdefault(silo_products(e)[0],[]).append(e)
    dps=[d for d in ALLDPS if d['fac']==fid and d['pid']]
    rows=[]
    for pid in list(silos)+[d['pid'] for d in dps if d['pid'] not in silos]:
        if any(r['pid']==pid for r in rows): continue
        mine=[d for d in dps if d['pid']==pid]; r={'pid':pid,'label':plabel(pid),'col':col(pid),**met(mine),'ch':[]}
        for ch in sorted({d['ch'] for d in mine},key=lambda c:({'EXT':0,'INT':1,'IND':2}.get(c,3),c)):
            m=met([d for d in mine if d['ch']==ch])
            if any(m.values()): r['ch'].append({'name':ch,**m})
        if pid in silos:
            ss=silos[pid]; inv=lambda i:round(sum(num(hist('inventoryHistory',x['id'],i)) for x in ss))
            r['inv']=[inv(NOW-7),inv(NOW),inv(NOW+7),inv(NOW+15)]; r['spark']=[inv(i) for i in range(NOW-7,NOW+16)]
            r['cap']=round(sum(num((x.get('props') or {}).get('max_capacity')) for x in ss))
            r['floor']=round(sum(num((x.get('props') or {}).get('min_level')) if x['type']=='packed_silo' else num((x.get('props') or {}).get('critical_floor_pct'))/100*num((x.get('props') or {}).get('max_capacity')) for x in ss))
        if 'inv' in r and max(r['spark'])>0 or r['ch']: rows.append(r)
    order={'clinker':0,'cement_bulk':1,'cement_packed':2,'additive':3}
    rows.sort(key=lambda r:(order.get(PR.get(r['pid'],{}).get('category'),4),-r['r30'],-r.get('cap',0)))
    for r in rows: del r['pid']
    return rows
OUT=[]
for region in REGIONS:
    COLMAP.clear()
    facs=[f for f in DB['facilities'] if SUB.get(f.get('sub_region_id'))==region and f.get('status','active')=='active']
    if not facs: print('no facilities in sub-region',region,file=sys.stderr); continue
    reg={'region':region,'plants':[plant(f['name']) for f in facs if f['type']=='plant'],'terms':[terminal(f['name']) for f in facs if f['type']=='terminal']}
    reg['summary']=[{'name':f['name'],'type':f['type'],'rows':summary(f['id'])} for f in sorted(facs,key=lambda f:f['type']!='plant') if f['type'] in('plant','terminal')]
    OUT.append(reg)
lastprod=max((r['date'][:10] for r in DB['real_production_daily'] if num(r.get('volume_t'))>0),default='')
DATA={'asof':ASOF.isoformat(),'asofLabel':f"{DOW[ASOF.weekday()]} {ASOF.day} {MON[ASOF.month-1]} {ASOF.year}",'week':ASOF.isocalendar()[1],
 'month':MON[ASOF.month-1],
 'days':[{'d':date(i).day,'w':DOW[date(i).weekday()],'off':offday(i),'lab':dlab(i)} for i in IDX],'nk':NK,
 'scenario':P.get('_facility',''),'simRun':((DB.get('simulation_runs') or [{}])[-1].get('run_at') or '')[:16].replace('T',' '),
 'fresh':{'production':lastprod,'shipments':max((r['date'][:10] for r in DB.get('real_shipments_daily',[])),default=''),'inventory':max((r['date'][:10] for r in DB.get('real_inventory_daily',[])),default='')},
 'regions':OUT}
tpl=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'weekly_report_template.html'),encoding='utf-8').read()
html=tpl.replace('/*DATA*/',json.dumps(DATA,separators=(',',':')).replace('</','<\\/'))
if not A.fragment: html='<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<style>body{margin:0}[hidden]{display:none!important}</style></head><body>\n'+html+'\n</body></html>\n'
out=A.out or os.path.join(os.path.dirname(os.path.abspath(src)),f"AVILA_Weekly_{ASOF.isoformat()}.html")
open(out,'w',encoding='utf-8').write(html)
print(f"Weekly report written: {out}  ({len(html)//1024} KB, {sum(1+len(r['plants'])+(1 if r['terms'] else 0) for r in OUT)} pages, as of {ASOF})")
