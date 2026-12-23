#!/usr/bin/env python3
"""Les autres actifs du site : devises, dollar index, indices, cryptos. Memes strategies et meme moteur que l'or.
Usage : python3 actifs.py <actif> [dossier_cache] [jour|tout]   -> out/a/<actif>/*.json (et v/*.json.gz avec « tout »)
« jour » : strategies journalieres et statistiques. « tout » : en plus, le grand test des variantes.
Sources : archives publiques a la minute (GitHub), Binance pour l'ether, fin de serie completee par Yahoo Finance ou Binance."""
import sys,os,io,json,gzip,shutil,time,zipfile,subprocess,datetime as dt,concurrent.futures as cf
import numpy as np,pandas as pd
import gold as g0,variantes as va
O_='https://codeload.github.com/bunqii/OANDA_%s/zip/HEAD'
FX=lambda p,**k:dict(dict(arch=f'{p}_{p}',yahoo=p+'=X',jyahoo=None,frais=(5e-5,3e-4),pas=1e-4,debut='2005-01-01',debutj='2005-01-01',split='2019-01-01',genre='fx',ep=(('2009-01-01',2.5),('2014-01-01',1.5))),**k)
A={'eurusd':FX('EURUSD'),'gbpusd':FX('GBPUSD'),'usdjpy':FX('USDJPY',pas=1e-2),'usdchf':FX('USDCHF'),'usdcad':FX('USDCAD'),'nzdusd':FX('NZDUSD',ep=(('2009-01-01',3),('2014-01-01',2))),
'audnzd':FX('AUDNZD',frais=(8e-5,4e-4),ep=(('2010-01-01',5),('2014-01-01',3),('2018-01-01',1.5))),'audchf':FX('AUDCHF',frais=(8e-5,4e-4),ep=(('2010-01-01',5),('2014-01-01',3),('2018-01-01',1.5))),
'usdx':FX('USDX',arch=None,yahoo='DX-Y.NYB',jyahoo='DX-Y.NYB',pas=1e-2,frais=(1e-4,3e-4),debutj='1990-01-01'),
'nas100':FX('NAS100',arch='NAS100USD_US-Nas-100',yahoo='NQ=F',jyahoo='%5ENDX',pas=10,frais=(1e-4,3e-4),debutj='1990-01-01',genre='indice',ep=(('2009-01-01',3),('2014-01-01',2))),
'sp500':FX('SP500',arch='SPX500USD_US-SPX-500',yahoo='ES=F',jyahoo='%5EGSPC',pas=1,frais=(1e-4,3e-4),debutj='1990-01-01',genre='indice',ep=(('2009-01-01',3),('2014-01-01',2))),
'btcusd':FX('BTCUSD',arch=None,yahoo=None,bin='BTCUSDT',pas=100,frais=(5e-4,5e-4),debut='2013-03-01',debutj='2012-06-01',genre='crypto',ep=(('2018-01-01',5),('2021-01-01',2))),
'ethusd':FX('ETHUSD',arch=None,yahoo=None,bin='ETHUSDT',pas=5,frais=(5e-4,5e-4),debut='2017-08-18',debutj='2017-08-18',split='2022-01-01',genre='crypto',ep=(('2021-01-01',2),))}
# dollar index : formule officielle d'ICE
USDX=(50.14348112,{'EURUSD':-.576,'USDJPY':.136,'GBPUSD':-.119,'USDCAD':.091,'USDSEK':.042,'USDCHF':.036})
OHLC=['open','high','low','close']
def tele(u,m=300):
    r=subprocess.run(['curl','-sSfL','-m',str(m),'--retry','3',u],capture_output=True)
    if r.returncode:raise RuntimeError('Telechargement impossible : '+u)
    return r.stdout
def oanda(n):
    z=zipfile.ZipFile(io.BytesIO(tele(O_%n)));L=[pd.read_parquet(io.BytesIO(z.read(i))) for i in sorted(z.namelist()) if '/1/' in i and i.endswith('.parquet')]
    d=pd.concat(L);d.index=pd.to_datetime(d.time,unit='s').astype('datetime64[ns]');d=d.drop(columns='time').astype(float).sort_index();return d[~d.index.duplicated()]
def agrege(d,r='5min'):return d.resample(r).agg(va.AG).dropna()
def dollar1():
    """dollar index a la minute : ouvertures et clotures recomposees, meches estimees a un tiers de la somme de celles des devises (comme dans le direct)"""
    with cf.ThreadPoolExecutor(3) as e:L=dict(zip(USDX[1],e.map(lambda n:oanda(f'{n}_{n}')['2004-12-31':],USDX[1])))
    ix=pd.concat([v.close for v in L.values()],axis=1).ffill(limit=60).dropna().index;c0=np.log(USDX[0]);O=C=c0;H=B=0.
    for k,w in USDX[1].items():
        d=L.pop(k);c=d.close.reindex(ix).ffill();o,h,l=[d[x].reindex(ix).fillna(c) for x in('open','high','low')];O=O+w*np.log(o);C=C+w*np.log(c)
        u,v=np.log(h/np.maximum(o,c)).clip(lower=0),np.log(np.minimum(o,c)/l).clip(lower=0);H=H+abs(w)*(u if w>0 else v);B=B+abs(w)*(v if w>0 else u)
    o,c=np.exp(O),np.exp(C);return pd.DataFrame(dict(open=o,high=np.maximum(o,c)*np.exp(.33*H),low=np.minimum(o,c)*np.exp(-.33*B),close=c,volume=0.))
def dollar():
    """bougies d'une minute recomposees avec les six devises ; haut et bas estimes par la minute"""
    with cf.ThreadPoolExecutor(3) as e:L=dict(zip(USDX[1],e.map(lambda n:oanda(f'{n}_{n}')[['close']]['2004-12-31':],USDX[1])))
    P=pd.concat({k:v.close for k,v in L.items()},axis=1).ffill(limit=60).dropna();x=USDX[0]*np.exp(sum(w*np.log(P[k]) for k,w in USDX[1].items()))
    return pd.DataFrame(dict(open=x,high=x,low=x,close=x,volume=0.))
def binance(s,t0,t1=None,m=5):
    """bougies de m minutes, par blocs de 1000"""
    a=int(pd.Timestamp(t0).timestamp()*1000);b=int((pd.Timestamp(t1) if t1 else pd.Timestamp.utcnow()).timestamp()*1000);pas=60000*m*1000
    def f(t):
        for k in range(4):
            try:return json.loads(tele(f'https://data-api.binance.vision/api/v3/klines?symbol={s}&interval={m}m&startTime={t}&limit=1000&endTime={min(b,t+pas-1)}',30))
            except Exception as e:err=e;time.sleep(2+3*k)
        raise err
    with cf.ThreadPoolExecutor(6) as e:R=[r for l in e.map(f,range(a,b,pas)) for r in l]
    d=pd.DataFrame([[float(x) for x in r[1:6]] for r in R],columns=OHLC+['volume'],index=pd.to_datetime([r[0] for r in R],unit='ms').astype('datetime64[ns]'));return d[~d.index.duplicated()].sort_index()
def bitstamp():
    z=zipfile.ZipFile(io.BytesIO(tele('https://codeload.github.com/ff137/bitstamp-btcusd-minute-data/zip/HEAD')));N=[i for i in z.namelist() if '/data/' in i and i.endswith(('1min_2012-2025.csv.gz','1min_latest.csv'))];assert len(N)==2,N
    L=[]
    for n in sorted(N):
        b=z.read(n);d=pd.read_csv(io.BytesIO(gzip.decompress(b) if n.endswith('gz') else b));L.append(d)
    d=pd.concat(L);d.index=pd.to_datetime(d.timestamp,unit='s').astype('datetime64[ns]');d=d[OHLC+['volume']].astype(float).sort_index();return d[~d.index.duplicated(keep='last')]
def ouvert(d,crypto):
    if crypto:return d
    z=d.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)+pd.Timedelta(hours=7);return d[z.dayofweek<5]
MIN={}
def net(d,c):
    d=d[(d.close>0)&(d.low>0)];x=d.close;m=((x/x.shift()-1).abs()>.02)&((x.shift(-1)/x-1).abs()>.02)&((x.shift(-1)/x.shift()-1).abs()<.004);d=d[~m]
    hi,lo=d[['open','close']].max(axis=1),d[['open','close']].min(axis=1);b=.10 if c['genre']=='crypto' else .015;d=d.copy();d['high']=np.minimum(d.high,hi*(1+b));d['low']=np.maximum(d.low,lo*(1-b));return ouvert(d,c['genre']=='crypto')
def archive(k,c):
    """bougies de 5 minutes ; celles d'une minute restent dans MIN pour le grand test"""
    if k=='usdx':m=dollar();MIN[k]=lambda:dollar1()
    elif k=='btcusd':m=bitstamp();MIN[k]=lambda:m
    elif k=='ethusd':MIN[k]=lambda:binance('ETHUSDT',c['debut'],m=1);return net(binance('ETHUSDT',c['debut']),c)
    else:m=oanda(c['arch']);MIN[k]=lambda:m
    return net(agrege(m),c)
def minutes(k,c):
    if k not in MIN:raise SystemExit('Archives a la minute indisponibles : on garde les resultats precedents')
    m=net(MIN.pop(k)(),c);return va.courtes(m[m.index>=pd.Timestamp(c['debut'])-pd.Timedelta('10D')])
def donnees(k,c,cache,neuf):
    p,q=f'{cache}/{k}.pkl',f'{cache}/{k}-y5.pkl';base=None
    if not neuf and os.path.exists(p):base=pd.read_pickle(p)
    if base is None:
        try:base=archive(k,c);base.to_pickle(p)
        except Exception as e:
            print('archive :',e)
            if not os.path.exists(p):raise SystemExit("Pas d'historique pour "+k)
            base=pd.read_pickle(p)
    end=base.index[-1]
    if c['genre']=='crypto':
        t=binance(c['bin'],end-pd.Timedelta('1d'));t=t[:pd.Timestamp.utcnow().tz_localize(None)-pd.Timedelta('5min')];r=base.close.reindex(t.index).dropna();f=float((r/t.close.reindex(r.index)).median()) if len(r) else 1;t=t[t.index>end].copy();t[OHLC]*=f;return pd.concat([base,t]),None
    y=g0.fetch((k,c['yahoo'],'5m','60d'))[1].astype(float)
    if os.path.exists(q):y=pd.concat([pd.read_pickle(q),y]);y=y[~y.index.duplicated(keep='last')].sort_index()
    y=ouvert(y[y.index.second==0][:pd.Timestamp.utcnow().tz_localize(None)-pd.Timedelta('5min')],False);y=y[(y[OHLC]>0).all(axis=1)];y.to_pickle(q)
    v=pd.concat([base.close,y.close],axis=1,join='inner').dropna();t=y[y.index>end].copy();print('raccord :',len(v),'bougies communes, ecart median',f"{(v.iloc[:,0]/v.iloc[:,1]-1).median():.5%}" if len(v) else '-','fin archive',end,'ajout',len(t))
    if len(t):
        f=float((v.iloc[-500:,0]/v.iloc[-500:,1]).median()) if len(v) else base.close.iloc[-1]/t.open.iloc[0]
        t[OHLC]*=f;base=pd.concat([base,t])
    base=base.copy();base['volume']=0.;return base,(g0.fetch((k,c['jyahoo'],'1d',None))[1] if c['jyahoo'] else None)
def bougies(m5,D,c):
    cr=c['genre']=='crypto';ny=m5.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None);z=m5.copy();z.index=ny+pd.Timedelta(hours=7);z=z[~z.index.duplicated()].sort_index();O={}
    for n,k in va.TF[:-1]:
        if k<5:continue
        d=z if k==5 else z.resample(f'{k}min').agg(va.AG).dropna()
        if k==1440:
            fin=z.index[-1].hour==23 and z.index[-1].minute>=(50 if c['genre']!='indice' else 0) or c['genre']=='indice' and z.index[-1].hour>=23
            if not fin:d=d[:-1]
            if D is not None:
                j=d.index[(d.index>=c['debut'])][0];d=d[j:];o=D[D.index<j].dropna().copy();o=o[(o[OHLC]>0).all(axis=1)];f=d.open.iloc[0]/o.close.iloc[-1];o[OHLC]*=f if abs(f-1)<.03 else 1;o['high']=o[OHLC].max(axis=1);o['low']=o[OHLC].min(axis=1);o['volume']=0.;d=pd.concat([o,d])
        O[n]=d[OHLC+['volume']].astype(float)
    O['M5']=O['M5'][c['debut']:]
    return O
# ================= strategies journalieres
SANS={'nuit','jour','gap','automne'};NOM_J={'vote':None}
def choix(c):return [k for k,o in g0.R.items() if not o.get('ext') and not o.get('special') and k not in SANS and (c['genre']=='crypto' or not o.get('vol'))]
_d=None
def ini(d,c):
    global _d,_c;_d=d;_c=c
def ouvrier(k):
    d,c=_d,_c;o=g0.R[k];z=pd.Series(0.,index=d.index);s0=g0.START(d);pp=365 if c['genre']=='crypto' else 252;co=pd.Series(c['frais'][1]*va.epoque(d.index),index=d.index)
    def go(f=1,cost=co):
        n,p,t=g0.sim(d,o['fn'](d,f,None),z,cost);return n[s0:],p[s0:],t[s0:]
    st=lambda n:g0.st(n,z[n.index],pp);n,p,t=go();hn=g0.sim(d,g0.one(d),z,co)[0][s0:];h=len(n)//2
    x=dict(id=k,**st(n),sh1=st(n[:h])['sharpe'],sh2=st(n[h:])['sharpe'],expo=float(p.abs().mean()),orders=float((t>.02).sum()/(len(n)/pp)),nofee=st(go(1,0)[0])['sharpe'],fee4=st(go(1,co*4)[0])['sharpe'],**g0.trades(n,p))
    x['lo'],x['hi']=g0.boot(n.values,hn.values)*np.sqrt(pp/252) if k!='garder' else (0,0);x['now']=float(o['fn'](d,1,None).iloc[-1])
    yr=((1+n).groupby(n.index.year).prod()-1).to_dict();q=10000*(1+n).cumprod();cur=q.groupby(q.index.to_period('M')).last()
    return k,x,yr,cur,[] if o.get('sc',1)==0 else [(f,st(go(f)[0])['sharpe']) for f in(.5,.75,1,1.25,1.5,2)]
def baisses(x):
    v=(x/x.cummax()-1).values;L=[];i=0
    while i<len(v):
        if v[i]<0:
            j=i
            while j<len(v) and v[j]<0:j+=1
            b=i+int(np.argmin(v[i:j]));L.append(dict(peak=str(x.index[i-1].date()),low=str(x.index[b].date()),back=str(x.index[j].date()) if j<len(v) else None,depth=float(v[b])));i=j
        i+=1
    return sorted(L,key=lambda e:e['depth'])[:8]
def annexe(k):
    """valeur en dollars de la devise de cotation des croisees ; cours euro/couronne par semaine pour le dollar index"""
    if k=='audnzd':return dict(quote=float(g0.fetch(('x','NZDUSD=X','1d','1y'))[1].close.iloc[-1]))
    if k=='audchf':return dict(quote=float(1/g0.fetch(('x','USDCHF=X','1d','1y'))[1].close.iloc[-1]))
    if k=='usdx':
        a,b=[g0.fetch(('x',t,'1d','2y'))[1].close for t in('SEK=X','EURUSD=X')];x=(a*b).dropna();x=x[(x/x.rolling(9,min_periods=1).median()-1).abs()<.03].resample('W').last().dropna();return dict(eursek=[[str(i.date()),round(float(v),4)] for i,v in x.items()])
    return {}
def arr(o):
    if isinstance(o,dict):return {k:arr(v) for k,v in o.items()}
    if isinstance(o,(list,tuple)):return [arr(v) for v in o]
    if isinstance(o,(float,np.floating)):return None if not np.isfinite(o) else round(float(o),5 if abs(o)<20 else 3 if abs(o)<9000 else 1)
    return int(o) if isinstance(o,np.integer) else o
def jour(k,c,O,S):
    d=O['D1'][c['debutj']:];s0=g0.START(d);now=dt.datetime.now(dt.timezone.utc);w=lambda n,r:json.dump(dict(rows=arr(r)),open(f'{S}/{n}.json','w'),ensure_ascii=False,allow_nan=False,separators=(',',':'))
    import multiprocessing as mp
    with cf.ProcessPoolExecutor(os.cpu_count(),mp_context=mp.get_context('fork'),initializer=ini,initargs=(d,c)) as ex:R=list(ex.map(ouvrier,choix(c)))
    H=next(x for q,x,*_ in R if q=='garder');rows=[];Y=[];SE=[];CU={};yg=next(y for q,_,y,*_ in R if q=='garder')
    for q,x,yr,cur,se in R:
        x.update(name=g0.R[q]['name'],fam=g0.R[q]['fam'],kind='jour');x['verdict']=g0.verdict(x,H);rows.append(x);CU[q]=cur;Y+=[dict(id=q,year=int(y),ret=v,gold=yg[y]) for y,v in yr.items()];SE+=[dict(id=q,scale=f,sharpe=v) for f,v in se]
    rows.sort(key=lambda r:-r['sharpe'])
    for i,r in enumerate(rows):r['rank']=i+1
    w('strategies',rows);w('annees',Y);w('reglages',SE);w('courbes',[{'date':str(i.end_time.date()),**{q:round(float(v)) for q,v in r.items() if v==v}} for i,r in pd.DataFrame(CU).iterrows()])
    un=lambda x:x.set_axis((x.index-pd.Timedelta(hours=7)).tz_localize('America/New_York',ambiguous='NaT',nonexistent='NaT').tz_convert('UTC').tz_localize(None)).loc[lambda y:y.index.notna()]
    H1=un(O['H1'][c['debut']:]);IL,IC=va.longs(un(O['M5']),H1,None);it=[];n5,n1=un(O['M5'].tail(3000)),H1.tail(3000)
    for r in IL:it.append(dict(id=r['id'],name=g0.IR[r['id']]['name'],fam=g0.I,kind='intraday',tf=r['tf'],net=r['net'],nb=r['nb'],now=float(g0.IR[r['id']]['fn'](n5 if r['tf']=='M5' else n1).iloc[-1])))
    w('intraday',it);json.dump(IL,open(S+'/intralong.json','w'),separators=(',',':'));json.dump(IC,open(S+'/courbeslong.json','w'),separators=(',',':'))
    a=d;cl=a.close;P0=float(O['M5'].close.iloc[-1]);ref=lambda n:cl[:cl.index[-1]-pd.Timedelta(days=n)].iloc[-1];at=float(g0.atr(a,14).iloc[-1]);q=(1+g0.sim(d,g0.one(d),pd.Series(0.,index=d.index),c['frais'][1]*va.epoque(d.index))[0][s0:]).cumprod();ms=q.groupby(q.index.to_period('M')).first()
    w('or',[dict(price=P0,at=un(O['M5'].tail(1)).index[-1].strftime('%Y-%m-%dT%H:%MZ'),computed=now.strftime('%Y-%m-%dT%H:%MZ'),lastday=str(d.index[-1].date()),start=str(s0.date()),d1=P0/cl.iloc[-1]-1,m1=P0/ref(30)-1,y1=P0/ref(365)-1,high=float(a.high.max()),highdate=str(a.high.idxmax().date()),fromhigh=P0/float(a.high.max())-1,atr=at,atrpct=at/P0,mm200=float(cl.rolling(200).mean().iloc[-1]),rsi=float(g0.rsi(cl,14).iloc[-1]),h20=float(a.high.tail(20).max()),l20=float(a.low.tail(20).min()),h52=float(a.high[a.index[-1]-pd.Timedelta(days=365):].max()),l52=float(a.low[a.index[-1]-pd.Timedelta(days=365):].min()),dcaput=100*len(ms),dcaval=float((100/ms).sum()*q.iloc[-1]),dcaone=float(100*len(ms)*q.iloc[-1]),split=c['split'],frais=list(c['frais']),debut5=str(O['M5'].index[0].date()),epoques=[list(x) for x in c['ep']],**annexe(k))])
    r=cl.pct_change();mo=cl.groupby(cl.index.to_period('M')).last().pct_change().dropna()[:-1];J=['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche']
    w('mois',[dict(label=g0.FR[i-1],avg=float(x.mean()),up=float((x>0).mean()),n=len(x)) for i,x in mo.groupby(mo.index.month)]);r=r.dropna();w('jours',[dict(label=J[i],avg=float(x.mean()),up=float((x>0).mean()),n=len(x)) for i,x in r.groupby(r.index.dayofweek) if len(x)>50])
    h=H1.tail(24*365*3);ph=h.index.tz_localize('UTC').tz_convert('Europe/Paris').hour;am=(h.high-h.low)/h.close;w('heures',[dict(label=f'{i} h',range=float(am[ph==i].mean())) for i in range(24) if (ph==i).sum()>50])
    w('baisses',baisses(cl));w('historique',[dict(date=str(i.end_time.date()),p=float(z)) for i,z in cl.groupby(cl.index.to_period('M')).last().items()])
    # correlations hebdomadaires
    M=[('usdx','DX-Y.NYB','Dollar index'),('or','GC=F','Or'),('sp500','%5EGSPC','S&P 500'),('nas100','%5ENDX','Nasdaq 100'),('btcusd','BTC-USD','Bitcoin'),('petrole','CL=F','Pétrole'),('taux','%5ETNX','Taux américain à 10 ans'),('vix','%5EVIX','Peur (VIX)')];M=[m for m in M if m[0]!=k]
    with cf.ThreadPoolExecutor(3) as e:X=dict(e.map(g0.fetch,[(m[0],m[1],'1d',None) for m in M]))
    cr=[];W=cl.resample('W-FRI').last()
    for a_,_,nm in M:
        z=X[a_].close;v=pd.concat([W,z[z>0].resample('W-FRI').last()],axis=1).pct_change().dropna();cr.append(dict(k=a_,label=nm,all=float(v.corr().iloc[0,1]),y1=float(v.tail(52).corr().iloc[0,1])))
    w('correlations',cr)
    for n in('ailleurs','courbesintra'):w(n,[])
    assert len(rows)>60 and (pd.Timestamp.now()-d.index[-1]).days<8,'controle de coherence';print(k,'OK',len(rows),'journalieres depuis',s0.date(),'derniere seance',d.index[-1].date(),'cours',P0,flush=True)
def regle(c):
    """adapte le moteur du grand test a l'actif"""
    va.COST,va.COST_NY=c['frais'];va.EPOQUES=c['ep'];va.START=c['debut'];va.START_D=c['debutj'];va.SPLIT=c['split'];va.PPY=365. if c['genre']=='crypto' else 252.;va.TF=[t for t in va.TF if t[0]!='DL']
    f=va.FAM['rond'];f['grille']=[(round(x[0]*c['pas'],6),)+tuple(x[1:]) for x in f['grille']];f['noms']=['Pas','Durée','Mode']
    if c['genre']!='crypto':
        for q in('volpic','obv'):va.FAM.pop(q)
        va.FAM['vwap'].update(nom='Prix moyen de la journée (VWAP sans volume)',texte='Prix moyen de la journée. Ce marché ne publie pas son volume total : chaque bougie compte pareil. En rebond on parie sur le retour, en tendance on suit l’écart.')
    else:va.FAM['volpic']['texte']='Bougie avec bien plus d’échanges que d’habitude : on suit ou on contre son sens.'
def main(k,cache='cache_var',mode='jour'):
    c=A[k];os.makedirs(cache,exist_ok=True);S=f'out/a/{k}';shutil.rmtree(S,ignore_errors=True);os.makedirs(S);t0=time.time();tf=va.TF;p=f'{cache}/{k}.pkl'
    m5,D=donnees(k,c,cache,mode=='tout' or not os.path.exists(p) or time.time()-os.path.getmtime(p)>9*864e2);O=bougies(m5,D,c);print(k,{n:(len(v),str(v.index[0])[:10],str(v.index[-1])) for n,v in O.items()},round(time.time()-t0),flush=True)
    if k=='usdx':   # indice recalcule ici : son historique horaire evite au navigateur de redemander cinq devises
        h=m5[OHLC][m5.index[-1]-pd.Timedelta('400D'):].resample('1h').agg(dict(open='first',high='max',low='min',close='last')).dropna();h=h[1:-1];json.dump([[int(t.value//10**6) if h.index.unit=='ns' else int(t.timestamp()*1000)]+[round(float(x),3) for x in r] for t,r in zip(h.index,h.values)],open(S+'/h1.json','w'),separators=(',',':'))
    regle(c);jour(k,c,O,S);print('journalier',round(time.time()-t0),flush=True)
    if mode=='tout':
        b=f'{cache}/bars.pkl';V=S+'/v';os.makedirs(V);O.update(minutes(k,c));print('minute',{n:(len(O[n]),str(O[n].index[0]),str(O[n].index[-1])) for n in('M1','M3')},round(time.time()-t0),flush=True);pd.to_pickle(O,b);va.grand(O,b,V,t0);os.replace(V+'/index.json',S+'/index.json')   # dossier a part : heures et mois existent aussi en journalier
        for f in list(va.FAM):
            with open(f'{V}/{f}.json','rb') as i,gzip.GzipFile(f'{V}/{f}.json.gz','wb',9,mtime=0) as o:shutil.copyfileobj(i,o)
            os.remove(f'{V}/{f}.json')
    print('fini',round(time.time()-t0),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
