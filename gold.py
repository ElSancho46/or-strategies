#!/usr/bin/env python3
"""Tableau de bord Or : telecharge les cours (Yahoo Finance), rejoue toutes les strategies, ecrit les fichiers JSON.
Usage : python3 gold.py [dossier_cache]   -> dossier out/
Journalier : signal a la cloture J, ordre execute a l'ouverture J+1. Frais 0,05 % par ordre.
Intraday : signal a la fin de la bougie, position prise a cette cloture. Frais 0,01 % par ordre."""
import io,json,subprocess,sys,os,datetime as dt,concurrent.futures as cf,warnings
import numpy as np,pandas as pd
warnings.filterwarnings('ignore')
COST=.0005;ICOST=.0001;TICK={'GLD':'GLD','GC':'GC=F','SLV':'SLV','GDX':'GDX','UGL':'UGL','SPY':'SPY','BTC':'BTC-USD','IEF':'IEF','TLT':'TLT','TIP':'TIP','DXY':'DX-Y.NYB','TNX':'%5ETNX','VIX':'%5EVIX','PPLT':'PPLT','CPER':'CPER','IRX':'%5EIRX','SI':'SI=F'}
def fetch(a):
    n,t,iv,rg=a;q='period1=0&period2=4000000000' if rg is None else 'range='+rg
    for k in range(3):
        try:
            x=subprocess.run(['curl','-sS','-m','60','-A','Mozilla/5.0',f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?{q}&interval={iv}&events=div%2Csplit'],capture_output=True,text=True).stdout
            r=json.loads(x)['chart']['result'][0];o=r['indicators']['quote'][0]
            d=pd.DataFrame({k:o[k] for k in('open','high','low','close','volume')},index=pd.to_datetime(r['timestamp'],unit='s'),dtype=float)
            if iv=='1d':
                f=np.array(r['indicators']['adjclose'][0]['adjclose'],float)/d.close.values
                for c in('open','high','low','close'):d[c]*=f
                d.index=d.index.normalize()
            d=d[~d.index.duplicated(keep='last')].dropna(subset=['open','high','low','close']);assert len(d)>100
            return n,d
        except Exception as e: err=e
    raise SystemExit(f'Telechargement impossible : {n} ({err}). Ne rien publier.')
def load(cache=None):
    if cache and os.path.exists(cache+'/all.pkl'): return pd.read_pickle(cache+'/all.pkl')
    J=[(n,t,'1d',None) for n,t in TICK.items()]+[('H1','GC=F','1h','730d'),('M5','GC=F','5m','60d')]
    with cf.ThreadPoolExecutor(4) as p: D=dict(p.map(fetch,J))
    if cache: os.makedirs(cache,exist_ok=True);pd.to_pickle(D,cache+'/all.pkl')
    return D
# ---------- indicateurs
S=pd.Series
def sma(x,n):return x.rolling(n).mean()
def ema(x,n):return x.ewm(span=n,adjust=False).mean()
def wma(x,n):
    w=np.arange(1,n+1.);return x.rolling(n).apply(lambda v:v@w/w.sum(),raw=True)
def rma(x,n):return x.ewm(alpha=1/n,adjust=False).mean()
def rsi(x,n):
    d=x.diff();u=rma(d.clip(lower=0),n);v=rma((-d).clip(lower=0),n);return 100*u/(u+v)
def tr(d):
    p=d.close.shift();return pd.concat([d.high-d.low,(d.high-p).abs(),(d.low-p).abs()],axis=1).max(axis=1)
def atr(d,n):return rma(tr(d),n)
def hh(x,n):return x.rolling(n).max()
def ll(x,n):return x.rolling(n).min()
def hold(a,b):
    s=S(np.nan,index=a.index);s[b.fillna(False)]=0.;s[a.fillna(False)]=1.;return s.ffill().fillna(0.)
def ls(a,b):
    s=S(np.nan,index=a.index);s[b.fillna(False)]=-1.;s[a.fillna(False)]=1.;return s.ffill().fillna(0.)
def ev(a,n):return a.fillna(False).astype(float).rolling(n,min_periods=1).max()
def fl(x):return x.fillna(False).astype(float)
def nd(ix):
    """date de la prochaine seance (jour ouvre suivant pour la derniere)"""
    n=S(ix,index=ix).shift(-1);n.iloc[-1]=ix[-1]+pd.offsets.BDay(1);return n.dt
def supertrend(d,n,m):
    a=atr(d,n).values;h,l,c=d.high.values,d.low.values,d.close.values;mid=(h+l)/2;u=mid+m*a;b=mid-m*a;t=np.ones(len(c))
    for i in range(1,len(c)):
        if c[i-1]<=u[i-1]:u[i]=min(u[i],u[i-1])
        if c[i-1]>=b[i-1]:b[i]=max(b[i],b[i-1])
        t[i]=1 if c[i]>u[i-1] else 0 if c[i]<b[i-1] else t[i-1]
    return S(t,index=d.index)
def psar(d,af0,mx):
    h,l=d.high.values,d.low.values;up=True;s=l[0];e=h[0];af=af0;o=np.ones(len(h))
    for i in range(1,len(h)):
        s+=af*(e-s)
        if up:
            s=min(s,l[i-1],l[max(0,i-2)])
            if l[i]<s:up=False;s=e;e=l[i];af=af0
            elif h[i]>e:e=h[i];af=min(mx,af+af0)
        else:
            s=max(s,h[i-1],h[max(0,i-2)])
            if h[i]>s:up=True;s=e;e=h[i];af=af0
            elif l[i]<e:e=l[i];af=min(mx,af+af0)
        o[i]=up
    return S(o,index=d.index)
def dmi(d,n):
    u=d.high.diff();w=-d.low.diff();a=atr(d,n);p=100*rma(u.where((u>w)&(u>0),0.),n)/a;m=100*rma(w.where((w>u)&(w>0),0.),n)/a
    return p,m,rma(100*(p-m).abs()/(p+m),n)
def loop(d,entry,exit_):
    """entry(i)->stop,cible ou None ; sortie si stop ou cible touches en cloture, ou exit_(i,i0)"""
    c=d.close.values;p=np.zeros(len(c));on=False
    for i in range(1,len(c)):
        if on and (c[i]<=st or c[i]>=tg or exit_(i,i0)):on=False
        if not on:
            r=entry(i)
            if r:st,tg=r;on=True;i0=i
        p[i]=on
    return S(p,index=d.index)
def w(n,f):return max(2,int(round(n*f)))
R={}
def reg(k,name,fam,**o):
    def z(fn):R[k]=dict(name=name,fam=fam,fn=fn,**o);return fn
    return z
C='Conserver';T='Tendance';B='Rebond';V='Cassure et volatilité';K='Chandeliers et figures';P='Price action';Q='Calendrier';M='Marchés liés';U='Volume';I='Intraday';G='Gestion et combinaisons'
one=lambda d:S(1.,index=d.index)
# ---------- conserver
reg('garder','Acheter et garder',C,sc=0)(lambda d,f,X:one(d))
# ---------- tendance
reg('mm50','Moyenne mobile 50 jours',T)(lambda d,f,X:fl(d.close>sma(d.close,w(50,f))))
reg('mm200','Moyenne mobile 200 jours',T)(lambda d,f,X:fl(d.close>sma(d.close,w(200,f))))
reg('mm200ls','Moyenne 200 jours, achat et vente',T)(lambda d,f,X:fl(d.close>sma(d.close,w(200,f)))*2-1)
reg('golden','Croix dorée 50/200',T)(lambda d,f,X:fl(sma(d.close,w(50,f))>sma(d.close,w(200,f))))
reg('ema921','Croisement EMA 9/21',T)(lambda d,f,X:fl(ema(d.close,w(9,f))>ema(d.close,w(21,f))))
reg('ema2050','Croisement EMA 20/50',T)(lambda d,f,X:fl(ema(d.close,w(20,f))>ema(d.close,w(50,f))))
@reg('ema3','Triple EMA 10/20/50',T)
def _(d,f,X):
    a,b,c=[ema(d.close,w(n,f)) for n in(10,20,50)];return fl((a>b)&(b>c))
@reg('macd','MACD, ligne de signal',T)
def _(d,f,X):
    m=ema(d.close,w(12,f))-ema(d.close,w(26,f));return fl(m>ema(m,w(9,f)))
reg('macd0','MACD, ligne zéro',T)(lambda d,f,X:fl(ema(d.close,w(12,f))>ema(d.close,w(26,f))))
@reg('hull','Moyenne de Hull 55',T)
def _(d,f,X):
    n=w(55,f);h=wma(2*wma(d.close,n//2)-wma(d.close,n),w(n**.5,1));return fl(h>h.shift(2))
@reg('kama','Moyenne adaptative de Kaufman',T)
def _(d,f,X):
    n=w(10,f);c=d.close.values;er=((d.close-d.close.shift(n)).abs()/d.close.diff().abs().rolling(n).sum()).fillna(0).values;k=(er*(2/3-2/31)+2/31)**2;a=c.copy()
    for i in range(1,len(c)):a[i]=a[i-1]+k[i]*(c[i]-a[i-1])
    return fl(d.close>S(a,index=d.index))
reg('supertrend','Supertrend 10/3',T)(lambda d,f,X:supertrend(d,w(10,f),3*f**.5))
reg('sar','SAR parabolique',T)(lambda d,f,X:psar(d,.02/f,.2/f))
@reg('adx','ADX et directions (DMI)',T)
def _(d,f,X):
    p,m,a=dmi(d,w(14,f));return hold((p>m)&(a>20),p<m)
@reg('ichimoku','Ichimoku',T)
def _(d,f,X):
    q=lambda n:(hh(d.high,w(n,f))+ll(d.low,w(n,f)))/2;t,k=q(9),q(26);A=((t+k)/2).shift(w(26,f));Bk=q(52).shift(w(26,f));top=pd.concat([A,Bk],axis=1).max(axis=1)
    return hold((d.close>top)&(t>k),d.close<k)
@reg('aroon','Aroon 25',T)
def _(d,f,X):
    n=w(25,f);u=d.high.rolling(n+1).apply(np.argmax,raw=True);l=d.low.rolling(n+1).apply(np.argmin,raw=True);return fl(u>l)
@reg('vortex','Vortex 14',T)
def _(d,f,X):
    n=w(14,f);return fl((d.high-d.low.shift()).abs().rolling(n).sum()>(d.low-d.high.shift()).abs().rolling(n).sum())
@reg('trix','TRIX 15',T)
def _(d,f,X):
    e=d.close
    for _ in range(3):e=ema(e,w(15,f))
    return fl(e>e.shift())
reg('regression','Pente de régression 60 jours',T)(lambda d,f,X:fl(np.log(d.close).rolling(w(60,f)).apply(lambda v:np.polyfit(np.arange(len(v)),v,1)[0],raw=True)>0))
@reg('heikin','Heikin-Ashi',T)
def _(d,f,X):
    c=((d.open+d.high+d.low+d.close)/4).values;o=c.copy()
    for i in range(1,len(c)):o[i]=(o[i-1]+c[i-1])/2
    g=S(c>o,index=d.index).astype(float);n=w(2,f);return hold(g.rolling(n).min()==1,g.rolling(n).max()==0)
reg('mom1','Momentum 1 mois',T)(lambda d,f,X:fl(d.close>d.close.shift(w(21,f))))
reg('mom3','Momentum 3 mois',T)(lambda d,f,X:fl(d.close>d.close.shift(w(63,f))))
reg('mom12','Momentum 12 mois',T)(lambda d,f,X:fl(d.close>d.close.shift(w(252,f))))
reg('mom12ls','Momentum 12 mois, achat et vente',T)(lambda d,f,X:fl(d.close>d.close.shift(w(252,f)))*2-1)
reg('haut52','Proche du plus haut annuel',T)(lambda d,f,X:hold(d.close>.97*hh(d.close,w(252,f)),d.close<.92*hh(d.close,w(252,f))))
reg('chandelier','Sortie Chandelier (stop suiveur)',T)(lambda d,f,X:hold(d.close>=hh(d.close,w(22,f)),d.close<hh(d.high,w(22,f))-3*atr(d,w(22,f))))
# ---------- cassure
reg('donchian20','Cassure Donchian 20/10',V)(lambda d,f,X:hold(d.close>=hh(d.close,w(20,f)),d.close<=ll(d.close,w(10,f))))
reg('donchian55','Cassure Donchian 55/20',V)(lambda d,f,X:hold(d.close>=hh(d.close,w(55,f)),d.close<=ll(d.close,w(20,f))))
@reg('tortue','Système des Tortues, achat et vente',V)
def _(d,f,X):
    a,b=w(55,f),w(20,f);return hold(d.close>=hh(d.close,a),d.close<=ll(d.close,b))-hold(d.close<=ll(d.close,a),d.close>=hh(d.close,b))
@reg('bollcass','Bollinger, cassure',V)
def _(d,f,X):
    n=w(20,f);m=sma(d.close,n);return hold(d.close>m+2*d.close.rolling(n).std(),d.close<m)
@reg('squeeze','Bollinger, compression (squeeze)',V)
def _(d,f,X):
    n=w(20,f);m=sma(d.close,n);s=d.close.rolling(n).std();q=s/m;t=ev(q<=q.rolling(126).quantile(.1),5)>0;return hold(t&(d.close>m+2*s),d.close<m)
reg('keltcass','Keltner, cassure',V)(lambda d,f,X:hold(d.close>ema(d.close,w(20,f))+2*atr(d,w(10,f)),d.close<ema(d.close,w(20,f))))
reg('atrcass','Cassure de volatilité (ATR)',V)(lambda d,f,X:ev(d.close>d.close.shift()+1.5*atr(d,w(14,f)).shift(),w(5,f)))
@reg('nr7','NR7, plus petite amplitude de 7 jours',V)
def _(d,f,X):
    r=d.high-d.low;return ev((r.shift()<=ll(r,w(7,f)).shift())&(d.close>d.high.shift()),5)
reg('insidebar','Inside bar',V)(lambda d,f,X:ev((d.high.shift()<d.high.shift(2))&(d.low.shift()>d.low.shift(2))&(d.close>d.high.shift(2)),w(5,f)))
# ---------- rebond
reg('rsi2','RSI 2, repli dans la tendance',B)(lambda d,f,X:hold((rsi(d.close,2)<10)&(d.close>sma(d.close,w(200,f))),d.close>sma(d.close,w(5,f))))
@reg('rsi14','RSI 14, 30/70',B)
def _(d,f,X):
    r=rsi(d.close,w(14,f));return hold(r<30,r>70)
reg('rsi50','RSI 14 au-dessus de 50',T)(lambda d,f,X:fl(rsi(d.close,w(14,f))>50))
@reg('bollreb','Bollinger, rebond',B)
def _(d,f,X):
    n=w(20,f);m=sma(d.close,n);return hold(d.close<m-2*d.close.rolling(n).std(),d.close>m)
reg('keltreb','Keltner, rebond',B)(lambda d,f,X:hold(d.close<ema(d.close,w(20,f))-2*atr(d,w(10,f)),d.close>ema(d.close,w(20,f))))
@reg('stoch','Stochastique 14/3',B)
def _(d,f,X):
    n=w(14,f);k=(100*(d.close-ll(d.low,n))/(hh(d.high,n)-ll(d.low,n))).rolling(3).mean();return hold(k<20,k>80)
@reg('cci','CCI 20',B)
def _(d,f,X):
    n=w(20,f);p=(d.high+d.low+d.close)/3;c=(p-sma(p,n))/(.015*p.rolling(n).apply(lambda v:np.abs(v-v.mean()).mean(),raw=True));return hold(c<-100,c>100)
@reg('williams','Williams %R',B)
def _(d,f,X):
    n=w(10,f);r=-100*(hh(d.high,n)-d.close)/(hh(d.high,n)-ll(d.low,n));return hold((r<-90)&(d.close>sma(d.close,200)),r>-30)
reg('zscore','Écart à la moyenne (z-score)',B)(lambda d,f,X:(-(d.close-sma(d.close,w(60,f)))/d.close.rolling(w(60,f)).std()/2).clip(-1,1).fillna(0))
@reg('ibs','Clôture en bas de séance (IBS)',B)
def _(d,f,X):
    i=(d.close-d.low)/(d.high-d.low).replace(0,np.nan);return hold(i<.2/f**.5,i>.8)
reg('baisse3','Trois baisses de suite',B)(lambda d,f,X:hold((d.close.diff()<0).astype(float).rolling(w(3,f)).min()==1,d.close>d.close.shift()))
reg('double7','Double 7 de Connors',B)(lambda d,f,X:hold((d.close<=ll(d.close,w(7,f)))&(d.close>sma(d.close,200)),d.close>=hh(d.close,w(7,f))))
@reg('divergence','Divergence RSI',B)
def _(d,f,X):
    r=rsi(d.close,14);n=w(20,f);a=(d.close<=ll(d.close,n))&(d.close<ll(d.close,n).shift(n//2))&(r>ll(r,n).shift(n//2)+3);return ev(a,10)
reg('krach5','Acheter les chutes de 5 %',B)(lambda d,f,X:hold(d.close<(1-.05*f)*hh(d.close,20),d.close>=.99*hh(d.close,20)))
reg('gap','Comblement de gap baissier',B,special='gap')(lambda d,f,X:fl(d.open<d.close.shift()*(1-.005*f)))
# ---------- chandeliers
def body(d):return (d.close-d.open)
def down(d):return d.close.shift()<sma(d.close,10).shift()
@reg('avalement','Avalement haussier',K)
def _(d,f,X):
    b=body(d);return ev((b.shift()<0)&(b>0)&(d.open<=d.close.shift())&(d.close>=d.open.shift())&down(d),w(5,f))
@reg('marteau','Marteau et pin bar',K)
def _(d,f,X):
    b=body(d).abs();r=d.high-d.low;lo=d[['open','close']].min(axis=1)-d.low;return ev((lo>2*b)&(lo>.6*r)&down(d),w(5,f))
@reg('etoile','Étoile du matin',K)
def _(d,f,X):
    b=body(d);a=atr(d,14);return ev((b.shift(2)<-.6*a.shift(2))&(b.shift().abs()<.3*a.shift())&(b>.5*a)&(d.close>(d.open.shift(2)+d.close.shift(2))/2),w(5,f))
@reg('soldats','Trois soldats blancs',K)
def _(d,f,X):
    g=(body(d)>.3*atr(d,14))&(d.close>d.close.shift());return ev(g&g.shift(1,fill_value=False)&g.shift(2,fill_value=False),w(5,f))
@reg('doji','Doji après une baisse',K)
def _(d,f,X):
    return ev((body(d).abs()<.1*(d.high-d.low))&(d.close<d.close.shift(5)),w(5,f))
def pivots(d,k):
    l=d.low.values;h=d.high.values;n=len(l);L=[];H=[]
    lo=d.low.rolling(2*k+1,center=True).min().values;hi=d.high.rolling(2*k+1,center=True).max().values
    return np.where(l==lo)[0],np.where(h==hi)[0]
@reg('doublebas','Double creux',K)
def _(d,f,X):
    k=w(5,f);L,_=pivots(d,k);l,h,c=d.low.values,d.high.values,d.close.values;e={}
    for a,b in zip(L,L[1:]):
        if 10<=b-a<=60 and abs(l[b]/l[a]-1)<.015:
            nk=h[a:b+1].max()
            for i in range(b+k,min(b+30,len(c))):
                if c[i]<min(l[a],l[b]):break
                if c[i]>nk:e[i]=(min(l[a],l[b]),nk+(nk-min(l[a],l[b])));break
    return loop(d,lambda i:e.get(i),lambda i,j:i-j>=40)
@reg('tetepaules','Tête et épaules inversée',K)
def _(d,f,X):
    k=w(5,f);L,_=pivots(d,k);l,h,c=d.low.values,d.high.values,d.close.values;e={}
    for a,b,g in zip(L,L[1:],L[2:]):
        if l[b]<l[a]*.995 and l[b]<l[g]*.995 and abs(l[a]/l[g]-1)<.03 and g-a<=90:
            nk=max(h[a:b+1].max(),h[b:g+1].max())
            for i in range(g+k,min(g+30,len(c))):
                if c[i]<l[b]:break
                if c[i]>nk:e[i]=(l[g],nk+(nk-l[b]));break
    return loop(d,lambda i:e.get(i),lambda i,j:i-j>=60)
# ---------- price action
@reg('support','Rebond sur support',P)
def _(d,f,X):
    s=ll(d.low,w(60,f)).shift(5);a=atr(d,14);c=d.close.values;g=((d.low<=s+.5*a)&(d.close>s)&(d.close>d.open)).values;sv,av=s.values,a.values
    return loop(d,lambda i:(sv[i]-av[i],c[i]+3*av[i]) if g[i] else None,lambda i,j:i-j>=20)
@reg('repli','Cassure puis retest',P)
def _(d,f,X):
    n=w(40,f);r=hh(d.high,n).shift(10);br=(d.close.shift(1).rolling(9).max()>r);a=atr(d,14);g=(br&(d.low<=r+.3*a)&(d.close>r)).values;c,av=d.close.values,a.values
    return loop(d,lambda i:(c[i]-1.5*av[i],c[i]+3*av[i]) if g[i] else None,lambda i,j:i-j>=20)
@reg('fibo','Retracement de Fibonacci 61,8 %',P)
def _(d,f,X):
    n=w(60,f);h,l,c=d.high.values,d.low.values,d.close.values;m=sma(d.close,200).values
    def e(i):
        if i<n or not c[i]>m[i]:return
        a=i-n;t=a+int(h[a:i+1].argmax());b=l[a:t+1].min();top=h[t];x=top-.618*(top-b)
        if t-a>10 and i-t>=3 and top/b>1.04 and l[i]<=x and c[i]>b and c[i]<top-.5*(top-b):return b,top
    return loop(d,e,lambda i,j:i-j>=60)
@reg('fvg','Fair value gap (SMC)',P)
def _(d,f,X):
    h,l,c=d.high.values,d.low.values,d.close.values;a=atr(d,14).values;z=[]
    def e(i):
        if i>2 and l[i]>h[i-2]+.1*f*a[i]:z.append((h[i-2],l[i],i));return
        for q in z[-5:][::-1]:
            if i-q[2]<=20 and l[i]<=q[1] and c[i]>q[0]:z.remove(q);return q[0]-.5*a[i],c[i]+2.5*a[i]
    return loop(d,e,lambda i,j:i-j>=15)
@reg('orderblock','Order block (SMC)',P)
def _(d,f,X):
    o,h,l,c=[d[k].values for k in('open','high','low','close')];a=atr(d,14).values;z=[]
    def e(i):
        if i<5:return
        if c[i]-c[i-3]>2*f*a[i]:
            for j in range(i-3,i-7,-1):
                if j>0 and c[j]<o[j]:
                    if not z or z[-1][2]!=j:z.append((l[j],h[j],j,i))
                    break
            return
        for q in z[-4:][::-1]:
            if 1<i-q[3]<=40 and l[i]<=q[1] and c[i]>q[0]:z.remove(q);return q[0],c[i]+2*(c[i]-q[0])
    return loop(d,e,lambda i,j:i-j>=20)
reg('sweep','Prise de liquidité (sweep)',P)(lambda d,f,X:ev((d.low<ll(d.low,w(20,f)).shift())&(d.close>ll(d.low,w(20,f)).shift()),5))
@reg('structure','Structure de marché (BOS / CHoCH)',P)
def _(d,f,X):
    k=w(5,f);L,H=pivots(d,k);n=len(d);sl=np.full(n,np.nan);sh=sl.copy()
    for i in L:
        if i+k<n:sl[i+k]=d.low.values[i]
    for i in H:
        if i+k<n:sh[i+k]=d.high.values[i]
    return hold(d.close>S(sh,d.index).ffill(),d.close<S(sl,d.index).ffill())
@reg('pivot','Points pivots hebdomadaires',P)
def _(d,f,X):
    wk=d.index.to_period('W');g=d.groupby(wk).agg(h=('high','max'),l=('low','min'),c=('close','last'));p=((g.h+g.l+g.c)/3).shift();return fl(d.close>S(p.reindex(wk).values,index=d.index))
# ---------- calendrier
@reg('finmois','Changement de mois',Q,sc=0)
def _(d,f,X):
    ix=d.index;p=S(ix.to_period('M'),index=ix);r=p.groupby(p).cumcount();n=S(ix,index=ix).shift(-1);n.iloc[-1]=ix[-1]+pd.offsets.BDay(1);bd=S([len(pd.bdate_range(x,x+pd.offsets.MonthEnd(0)))for x in n],index=ix)
    r2=S([len(pd.bdate_range(x.replace(day=1),x))for x in n],index=ix);return fl((bd<=1)|(r2<=3))
reg('automne','Saison de l’or (août à février)',Q,sc=0)(lambda d,f,X:fl(nd(d.index).month.isin([8,9,10,11,12,1,2])))
reg('janvier','Effet janvier',Q,sc=0)(lambda d,f,X:fl(nd(d.index).month==1))
reg('mai','Vendre en mai',Q,sc=0)(lambda d,f,X:fl(nd(d.index).month.isin([11,12,1,2,3,4])))
reg('vendredi','Seulement le vendredi',Q,sc=0)(lambda d,f,X:fl(nd(d.index).dayofweek==4))
reg('nuit','Seulement la nuit',Q,sc=0,special='nuit')(lambda d,f,X:one(d))
reg('jour','Seulement la journée',Q,sc=0,special='jour')(lambda d,f,X:one(d))
# ---------- marches lies
al=lambda X,k,d:X[k].close.reindex(d.index.union(X[k].index)).ffill().reindex(d.index)
@reg('dollar','Dollar en baisse',M,ext=1)
def _(d,f,X):
    x=al(X,'DXY',d);return fl(x<sma(x,w(100,f)))
@reg('tauxreels','Taux réels en baisse',M,ext=1)
def _(d,f,X):
    x=al(X,'TIP',d);return fl(x>sma(x,w(100,f)))
@reg('taux10','Taux à 10 ans en baisse',M,ext=1)
def _(d,f,X):
    x=al(X,'TNX',d);return fl(x<sma(x,w(100,f)))
reg('vix','Peur sur les marchés (VIX)',M,ext=1)(lambda d,f,X:fl(al(X,'VIX',d)>sma(al(X,'VIX',d),w(50,f))))
@reg('bourse','Bourse en baisse',M,ext=1)
def _(d,f,X):
    x=al(X,'SPY',d);return fl(x<sma(x,w(200,f)))
@reg('orsp','Or plus fort que la bourse',M,ext=1)
def _(d,f,X):
    x=d.close/al(X,'SPY',d);return fl(x>sma(x,w(120,f)))
@reg('mines','Les mines donnent le signal',M,ext=1)
def _(d,f,X):
    x=al(X,'GDX',d)/d.close;return fl(x>sma(x,w(50,f)))
@reg('cuivre','Ratio cuivre/or',M,ext=1)
def _(d,f,X):
    x=al(X,'CPER',d)/d.close;return fl(x<sma(x,w(100,f)))
@reg('macrocombo','Dollar, taux et tendance réunis',M,ext=1)
def _(d,f,X):
    x,y=al(X,'DXY',d),al(X,'TIP',d);n=w(100,f);return (fl(x<sma(x,n))+fl(y>sma(y,n))+fl(d.close>sma(d.close,w(200,f))))/3
# ---------- volume
@reg('obv','OBV, volume cumulé',U,vol=1)
def _(d,f,X):
    o=(np.sign(d.close.diff()).fillna(0)*d.volume).cumsum();return fl(o>ema(o,w(50,f)))
@reg('mfi','MFI, flux monétaire',U,vol=1)
def _(d,f,X):
    p=(d.high+d.low+d.close)/3;q=p*d.volume;n=w(14,f);u=q.where(p>p.shift(),0).rolling(n).sum();v=q.where(p<p.shift(),0).rolling(n).sum();m=100*u/(u+v);return hold(m<25,m>75)
@reg('cmf','Flux de Chaikin (CMF)',U,vol=1)
def _(d,f,X):
    n=w(20,f);r=(d.high-d.low).replace(0,np.nan);return fl((((2*d.close-d.high-d.low)/r).fillna(0)*d.volume).rolling(n).sum()>0)
@reg('vwap20','VWAP 20 jours',U,vol=1)
def _(d,f,X):
    n=w(20,f);p=(d.high+d.low+d.close)/3;return fl(d.close>(p*d.volume).rolling(n).sum()/d.volume.rolling(n).sum())
reg('volpic','Pic de volume à la hausse',U,vol=1)(lambda d,f,X:ev((d.volume>2*sma(d.volume,20))&(d.close>d.close.shift()),w(10,f)))
# ---------- gestion et combinaisons
reg('volcible','Volatilité cible 10 %',G)(lambda d,f,X:(.10/(d.close.pct_change().rolling(w(20,f)).std()*252**.5)).clip(upper=1.5).fillna(0))
reg('tendvol','Tendance et volatilité cible',G)(lambda d,f,X:fl(d.close>sma(d.close,w(200,f)))*(.12/(d.close.pct_change().rolling(20).std()*252**.5)).clip(upper=1.5).fillna(0))
@reg('elder','Triple écran d’Elder',G)
def _(d,f,X):
    e=ema(d.close,w(65,f));k=(100*(d.close-ll(d.low,5))/(hh(d.high,5)-ll(d.low,5)));u=e>e.shift(5);return hold(u&(k<30),~u|(d.close<ll(d.low,10).shift()))
@reg('vote','Vote de cinq tendances',G)
def _(d,f,X):return sum(R[k]['fn'](d,f,X) for k in('mm200','golden','mom12','donchian55','macd0'))/5
@reg('tendrepli','Tendance longue, achat sur RSI faible',G)
def _(d,f,X):
    r=rsi(d.close,14);t=d.close>sma(d.close,w(200,f));return hold(t&(r<45),~t|(r>70))
reg('levier2','Levier 2 permanent',G,sc=0)(lambda d,f,X:2*one(d))
reg('levier5','Levier 5 permanent',G,sc=0)(lambda d,f,X:5*one(d))
@reg('martingale','Martingale',G,sc=0)
def _(d,f,X):
    r=d.close.pct_change().fillna(0).values;p=np.zeros(len(r));e=.25
    for i in range(1,len(r)):
        e=.25 if p[i-1]*r[i]>0 else min(20,e*2);p[i]=e
    return S(p,index=d.index)
@reg('antimartingale','Anti-martingale',G,sc=0)
def _(d,f,X):
    r=d.close.pct_change().fillna(0).values;p=np.zeros(len(r));e=.25
    for i in range(1,len(r)):
        e=min(2,e*2) if r[i]>0 else .25;p[i]=e
    return S(p,index=d.index)
@reg('grille','Robot en grille',G)
def _(d,f,X):
    c=d.close.values;p=np.zeros(len(c));lots=[];st=.02*f;ref=c[0]
    for i in range(len(c)):
        lots=[q for q in lots if c[i]<q*(1+st)]
        if not lots:
            if i==0 or p[i-1]>0:ref=c[i]
            ref=max(ref,c[i]);last=ref
        else:last=min(lots)
        if c[i]<=last*(1-st) and len(lots)<10:lots.append(c[i])
        p[i]=len(lots)/10
    return S(p,index=d.index)
@reg('ia','Apprentissage automatique',G,sc=0,ext=1)
def _(d,f,X):
    c=d.close;v=c.pct_change().rolling(20).std();F=pd.concat([c.pct_change(n)/v/n**.5 for n in(1,5,21,63,252)]+[rsi(c,14)/50-1,rsi(c,2)/50-1]+[al(X,k,d).pct_change(21)*10 for k in('DXY','TIP','SPY')],axis=1).fillna(0).clip(-5,5).values
    y=(c.shift(-6)/c.shift(-1)-1).values/v.values;out=np.zeros(len(c));A=np.c_[np.ones(len(F)),F]
    for s in range(756,len(c),252):
        t=slice(252,s-6);a,b=A[t],np.nan_to_num(y[t]);co=np.linalg.solve(a.T@a+100*np.eye(a.shape[1]),a.T@b);out[s:s+252]=(A[s:s+252]@co>0)
    return S(out,index=d.index)
# ---------- simulation journaliere
def sim(d,pos,cash,cost,special=None):
    c0=d.close.shift();on=(d.open/c0-1).fillna(0);idr=d.close/d.open-1;new=pos.shift(1).fillna(0);old=pos.shift(2).fillna(0)
    if special=='nuit':g=on;k=S(1.,index=d.index)*2;e=S(.5,index=d.index)
    elif special in('jour','gap'):
        q=pos if special=='gap' else one(d);g=q*idr;k=2*q;e=q*.5
    else:
        g=(1+old*on)*(1+new*idr)-1;k=(new-old).abs();e=(old+new)/2
    fin=(1-e.abs())*cash-(e.abs()-1).clip(lower=0)*.02/252
    return (g+fin-k*cost).clip(lower=-1),new if special!='gap' else pos,k
def st(n,cash,ppy=252):
    q=(1+n).cumprod();x=n-cash;sd=x.std();y=len(n)/ppy;dn=np.sqrt((x.clip(upper=0)**2).mean());dd=q/q.cummax().clip(lower=1)-1;cg=q.iloc[-1]**(1/y)-1
    uw=(dd<0).astype(int);lg=int(uw.groupby((uw==0).cumsum()).sum().max())
    return dict(cagr=cg,vol=n.std()*ppy**.5,sharpe=x.mean()/sd*ppy**.5 if sd>0 else 0,sortino=x.mean()/dn*ppy**.5 if dn>0 else 0,maxdd=dd.min(),capital=10000*q.iloc[-1],under=lg/ppy)
def trades(n,p,special=None):
    if special:
        r=n[p!=0].values if special=='gap' else n.values;L=np.ones(len(r))
    else:
        s=np.sign(p.values);ch=np.r_[True,s[1:]!=s[:-1]];g=np.cumsum(ch);t=pd.DataFrame(dict(g=g,s=s,l=np.log1p(np.clip(n.values,-.9999,None))));a=t[t.s!=0].groupby('g').l.agg(['sum','size']);r=np.expm1(a['sum'].values);L=a['size'].values
    if len(r)<3:return dict(nb=len(r))
    W=r[r>0];Z=r[r<=0];b=m=0
    for x in r:
        b=0 if x>0 else b+1;m=max(m,b)
    return dict(nb=len(r),win=len(W)/len(r),avgw=float(W.mean()) if len(W) else 0,avgl=float(Z.mean()) if len(Z) else 0,pf=float(W.sum()/-Z.sum()) if len(Z) and Z.sum()<0 else None,days=float(L.mean()),streak=m,best=float(r.max()),worst=float(r.min()))
def boot(a,b,B_=2000,L=63):
    rng=np.random.default_rng(7);n=len(a);k=n//L;s=rng.integers(0,n-L,(B_,k));o=[]
    for x in(a,b):
        c1=np.r_[0,np.cumsum(x)];c2=np.r_[0,np.cumsum(x*x)];m=(c1[s+L]-c1[s]).sum(1)/(k*L);v=(c2[s+L]-c2[s]).sum(1)/(k*L)-m*m;o.append(m/np.sqrt(np.maximum(v,1e-12))*252**.5)
    return np.percentile(o[0]-o[1],[2.5,97.5])
# ---------- intraday
IR={}
def ireg(k,name,tf):
    def z(fn):IR[k]=dict(name=name,tf=tf,fn=fn);return fn
    return z
def ny(d):return d.index.tz_localize('UTC').tz_convert('America/New_York')
def flat(p,m):
    p=p.copy();p[~m]=0;return p
@ireg('i_londres','Cassure du range asiatique','H1')
def _(d):
    t=ny(d);day=(t+pd.Timedelta(hours=6)).date;h=t.hour;o=np.zeros(len(d));c=d.close.values;H=d.high.values;L=d.low.values;cur=None
    for i in range(len(d)):
        if day[i]!=cur:cur=day[i];hi=-1e9;lo=1e9;p=0;done=False
        if h[i]>=18 or h[i]<3:hi=max(hi,H[i]);lo=min(lo,L[i])
        elif h[i]<12 and hi>0:
            if not done:
                if c[i]>hi:p=1;done=True
                elif c[i]<lo:p=-1;done=True
        else:p=0
        o[i]=p
    return S(o,index=d.index)
@ireg('i_orb','Cassure de l’ouverture de New York (ORB)','M5')
def _(d):
    t=ny(d);mn=t.hour*60+t.minute;day=t.date;o=np.zeros(len(d));c=d.close.values;H=d.high.values;L=d.low.values;cur=None
    for i in range(len(d)):
        if day[i]!=cur:cur=day[i];hi=-1e9;lo=1e9;p=0;done=False
        if 500<=mn[i]<530:hi=max(hi,H[i]);lo=min(lo,L[i])
        elif 530<=mn[i]<800 and hi>0:
            if not done:
                if c[i]>hi:p=1;done=True
                elif c[i]<lo:p=-1;done=True
            elif (p==1 and c[i]<lo) or (p==-1 and c[i]>hi):p=0
        else:p=0
        o[i]=p
    return S(o,index=d.index)
def sess(a,b):
    def z(d):
        h=np.asarray((ny(d)+pd.Timedelta(hours=1)).hour);return S(((h>=a)&(h<b) if a<b else (h>=a)|(h<b)).astype(float),index=d.index)
    return z
ireg('i_asie','Session asiatique seule','H1')(sess(18,3))
ireg('i_londsess','Session de Londres seule','H1')(sess(3,8))
ireg('i_nysess','Session de New York seule','H1')(sess(8,17))
ireg('i_ema1h','EMA 9/21 en 1 heure','H1')(lambda d:fl(ema(d.close,9)>ema(d.close,21))*2-1)
ireg('i_super1h','Supertrend en 1 heure','H1')(lambda d:supertrend(d,10,3)*2-1)
@ireg('i_rsi1h','RSI 14 en 1 heure','H1')
def _(d):
    r=rsi(d.close,14);return hold(r<30,r>50)-hold(r>70,r<50)
@ireg('i_macd1h','MACD en 1 heure','H1')
def _(d):
    m=ema(d.close,12)-ema(d.close,26);return fl(m>ema(m,9))*2-1
@ireg('i_sweep1h','Prise de liquidité en 1 heure','H1')
def _(d):
    a=ll(d.low,24).shift();b=hh(d.high,24).shift();return ev((d.low<a)&(d.close>a),6)-ev((d.high>b)&(d.close<b),6)
ireg('i_scalpema','Scalping EMA 9/21 en 5 minutes','M5')(lambda d:fl(ema(d.close,9)>ema(d.close,21))*2-1)
@ireg('i_scalprsi','Scalping RSI en 5 minutes','M5')
def _(d):
    r=rsi(d.close,7);return hold(r<20,r>50)-hold(r>80,r<50)
@ireg('i_scalpboll','Scalping Bollinger en 5 minutes','M5')
def _(d):
    m=sma(d.close,20);s=d.close.rolling(20).std();return hold(d.close<m-2*s,d.close>m)-hold(d.close>m+2*s,d.close<m)
@ireg('i_vwap','Retour au VWAP en 5 minutes','M5')
def _(d):
    g=np.asarray((ny(d)+pd.Timedelta(hours=6)).date);p=(d.high+d.low+d.close)/3;v=d.volume.fillna(0)+1;vw=(p*v).groupby(g).cumsum()/v.groupby(g).cumsum();s=(d.close-vw).rolling(78).std();return hold(d.close<vw-2*s,d.close>=vw)-hold(d.close>vw+2*s,d.close<=vw)
@ireg('i_fvg5','Fair value gap en 5 minutes','M5')
def _(d):
    a=atr(d,14);u=(d.low>d.high.shift(2)+.3*a);v=(d.high<d.low.shift(2)-.3*a);zu=d.high.shift(2).where(u).ffill(limit=24);zt=d.low.where(u).ffill(limit=24);yl=d.low.shift(2).where(v).ffill(limit=24);yb=d.high.where(v).ffill(limit=24)
    return ev(~u&(d.low<=zt)&(d.close>zu),12)-ev(~v&(d.high>=yb)&(d.close<yl),12)
def r4(o):
    if isinstance(o,dict):return {k:r4(v) for k,v in o.items()}
    if isinstance(o,(list,tuple)):return [r4(v) for v in o]
    if isinstance(o,(float,np.floating)):return None if not np.isfinite(o) else round(float(o),4 if abs(o)<100 else 0 if abs(o)>=9000 else 2)
    if isinstance(o,np.integer):return int(o)
    return o
def verdict(x,h):
    if x['id']=='garder':return 'reference'
    if x['capital']<100:return 'ruine'
    if x['lo']>0:return 'net'
    if x['hi']<0:return 'mauvais'
    if x['sharpe']>h['sharpe']:return 'prometteur' if x['sh1']>h['sh1'] and x['sh2']>h['sh2'] else 'instable'
    return 'moins'
def worker(a):
    k,D=a;o=R[k];d=D['GLD'];X=D;ca=cashof(D,d.index);s0=START(d);sp=o.get('special');res={}
    def go(f=1,cost=COST):
        n,p,t=sim(d,o['fn'](d,f,X),ca,cost,sp);return n[s0:],p[s0:],t[s0:]
    n,p,t=go();c=ca[s0:];hn=sim(d,one(d),ca,COST)[0][s0:];h=len(n)//2
    x=dict(id=k,**st(n,c),sh1=st(n[:h],c[:h])['sharpe'],sh2=st(n[h:],c[h:])['sharpe'],expo=float(p.abs().mean()) if sp!='nuit' and sp!='jour' else .5,orders=float((t>.02).sum()/(len(n)/252)),nofee=st(go(1,0)[0],c)['sharpe'],fee4=st(go(1,.002)[0],c)['sharpe'],**trades(n,p,sp))
    x['lo'],x['hi']=boot((n-c).values,(hn-c).values) if k!='garder' else (0,0)
    x['now']=float(o['fn'](d,1,X).iloc[-1])
    yr=((1+n).groupby(n.index.year).prod()-1).to_dict();q=10000*(1+n).cumprod();cur=q.groupby(q.index.to_period('M')).last()
    sens=[] if o.get('sc',1)==0 or k=='gap' and False else [(f,st(go(f)[0],c)['sharpe']) for f in(.5,.75,1,1.25,1.5,2)]
    mk=[]
    if not o.get('ext'):
        for m in('SLV','SPY','BTC'):
            e=D[m];ce=cashof(D,e.index);a0=START(e);cc=.002 if m=='BTC' else COST
            u=sim(e,o['fn'](e,1,X),ce,cc,sp)[0][a0:];v=sim(e,one(e),ce,cc)[0][a0:];pp=365 if m=='BTC' else 252;mk.append((m,st(u,ce[a0:],pp)['sharpe'],st(v,ce[a0:],pp)['sharpe']))
    return k,x,yr,cur,sens,mk
def START(d):return d.index[260]
def cashof(D,ix):return (D['IRX'].close.clip(lower=0).reindex(ix.union(D['IRX'].index)).ffill().reindex(ix).fillna(0)/100/252)
FR=['janv.','févr.','mars','avr.','mai','juin','juil.','août','sept.','oct.','nov.','déc.']
def portfolios(D):
    P_=pd.concat({k:D[k].close for k in('GLD','SPY','IEF','TLT','SLV','GDX','PPLT')},axis=1);g=D['GLD'].index;P_=P_.reindex(g).ffill(limit=3);r=P_.pct_change();ca=cashof(D,g);r['CASH']=ca;me=S(g,index=g).groupby(g.to_period('M')).max();L=P_.loc[me];ix=L.index;z=lambda **k:pd.DataFrame([k]*len(ix),index=ix)
    def port(W):
        W=W.reindex(columns=r.columns).fillna(0);x=None;pend=None;o=[];T_={i:W.loc[i].values for i in ix};RV=r.fillna(0).values;tu=[]
        for i,dd in enumerate(g):
            c=0;t=0
            if pend is not None:
                t=np.abs((pend-(x if x is not None else 0*pend))[:-1]).sum();c=t*COST;x=pend;pend=None
            if x is None:o.append(0.);tu.append(0)
            else:
                q=(x*RV[i]).sum();o.append(q-c);x=x*(1+RV[i])/(1+q);tu.append(t)
            if dd in T_ and T_[dd].sum()>0:pend=T_[dd]
        return S(o,index=g),W,S(tu,index=g)
    m12=L.pct_change(12);ra=(P_.GLD/P_.SLV);mr=(ra/ra.rolling(252).mean()).loc[ix];gs=pd.DataFrame(0.,index=ix,columns=r.columns);gs.loc[mr>1.0,'SLV']=1;gs.loc[~(mr>1.0),'GLD']=1
    mm=pd.DataFrame(0.,index=ix,columns=r.columns);cg=(1+ca).cumprod().loc[ix].pct_change(12)
    for i in ix:
        a,b=m12.GLD[i],m12.SPY[i]
        if np.isnan(a):continue
        mm.loc[i,'CASH' if max(a,b)<=cg[i] else 'GLD' if a>b else 'SPY']=1
    v=1/r[['SPY','IEF','GLD']].rolling(63).std().loc[ix];rp=v.div(v.sum(axis=1),axis=0)
    met=m12[['GLD','SLV','PPLT']];bm=pd.DataFrame(0.,index=ix,columns=r.columns)
    for i in ix:
        q=met.loc[i].dropna()
        if len(q):bm.loc[i,q.idxmax() if q.max()>cg[i] else 'CASH']=1
    # paires or/argent, neutre
    lr=np.log(P_.GLD/P_.SLV);zz=((lr-lr.rolling(120).mean())/lr.rolling(120).std());sg=S(np.nan,index=g);sg[zz>2]=-1;sg[zz<-2]=1;s0=(zz*zz.shift()<0);sg[s0&~(zz.abs()>2)]=0;sg=sg.ffill().fillna(0);q=sg.shift(1).fillna(0);pr=.5*q*(r.GLD-r.SLV).fillna(0)+ca-q.diff().abs().fillna(0)*COST
    O={'or10':('Une dose d’or de 10 %',C,port(z(SPY=.55,IEF=.35,GLD=.10))),'orbourse':('Moitié or, moitié bourse',C,port(z(SPY=.5,GLD=.5))),'permanent':('Portefeuille permanent',C,port(z(SPY=.25,TLT=.25,GLD=.25,CASH=.25))),'parite':('Parité de risque',C,port(rp)),
    'actmines':('Actions de mines d’or',C,port(z(GDX=1.))),'ratioargent':('Ratio or/argent, rotation',M,port(gs)),'orouactions':('Or ou bourse, le plus fort',M,port(mm)),'metaux':('Le meilleur métal du moment',M,port(bm)),
    'paire':('Arbitrage or/argent',M,(pr,pd.DataFrame({'GLD':sg}),q.diff().abs().fillna(0)))}
    return O,ca
def main(cache=None):
    D=load(cache);now=dt.datetime.now(dt.timezone.utc);lastfull=pd.Timestamp((now-dt.timedelta(hours=21)).date())  # une seance US compte comme terminee apres 21 h UTC
    spot=D['GC'];
    for k in TICK:D[k]=D[k][:lastfull]
    d=D['GLD'];s0=START(d);rows=[];Y=[];CU={};SE=[];MK=[]
    with cf.ProcessPoolExecutor() as ex:out=list(ex.map(worker,[(k,D) for k in R]))
    A={k:(x,yr,cur,sens,mk) for k,x,yr,cur,sens,mk in out}
    O,ca=portfolios(D);hn=sim(d,one(d),ca,COST)[0][s0:];c=ca[s0:];h=len(hn)//2
    for k,(name,fam,(n,W,tu)) in O.items():
        n=n[s0:]
        if k=='actmines':
            a=D['GDX'].index[2];n=n.where(n.index>=a,0)
        x=dict(id=k,**st(n,c),sh1=st(n[:h],c[:h])['sharpe'],sh2=st(n[h:],c[h:])['sharpe'],expo=1.,orders=float((tu[s0:]>.001).sum()/(len(n)/252)));x['lo'],x['hi']=boot((n-c).values,(hn-c).values);L=W.iloc[-1];L=L[L!=0]
        x['nowtext']=' + '.join(f'{round(abs(v)*100)} % '+{'GLD':'or','SPY':'bourse','IEF':'obligations','TLT':'obligations longues','SLV':'argent','GDX':'mines','PPLT':'platine','CASH':'liquidités'}[a] for a,v in L.items()) if k!='paire' else ('Aucune position' if not len(L) else 'Achat or, vente argent' if L.iloc[0]>0 else 'Vente or, achat argent')
        q=10000*(1+n).cumprod();A[k]=(x,((1+n).groupby(n.index.year).prod()-1).to_dict(),q.groupby(q.index.to_period('M')).last(),[],[]);R[k]=dict(name=name,fam=fam)
    # versements reguliers : 100 $ par mois
    q=(1+hn).cumprod();ms=q.groupby(q.index.to_period('M')).first();dca=dict(versé=100*len(ms),valeur=float((100/ms).sum()*q.iloc[-1]),unique=float(100*len(ms)*q.iloc[-1]))
    H=A['garder'][0];H.update(lo=0,hi=0)
    for k,(x,yr,cur,sens,mk) in A.items():
        x.update(name=R[k]['name'],fam=R[k]['fam'],kind='jour');x['verdict']=verdict(x,H);rows.append(x);CU[k]=cur
        Y+= [dict(key=f'{k}-{y}',id=k,year=int(y),ret=v,gold=A['garder'][1][y]) for y,v in yr.items()]
        SE+=[dict(key=f'{k}-{f}',id=k,scale=f,sharpe=v) for f,v in sens];MK+=[dict(key=f'{k}-{m}',id=k,market=m,sharpe=a,hold=b) for m,a,b in mk]
    rows.sort(key=lambda r:-r['sharpe'])
    for i,r in enumerate(rows):r['rank']=i+1
    IT=[];IC={}
    for k,o in IR.items():
        e=D[o['tf']].copy();e=e[~((e.high-e.low)==0)|(e.volume>0)];p=o['fn'](e).fillna(0);r=e.close.pct_change().fillna(0);q=p.shift(1).fillna(0);t=q.diff().abs().fillna(0);g=q*r;n=g-t*ICOST;b=(1+r).cumprod();z=(1+n).cumprod();zg=(1+g).cumprod()
        IT.append(dict(id=k,name=o['name'],fam=I,kind='intraday',tf=o['tf'],start=str(e.index[0].date()),end=str(e.index[-1].date()),net=z.iloc[-1]-1,gross=zg.iloc[-1]-1,gold=b.iloc[-1]-1,maxdd=(z/z.cummax().clip(lower=1)-1).min(),sides=int(t.sum()),now=float(p.iloc[-1]),**trades(n,q)));dz=e.index.date;zz=pd.DataFrame(dict(s=10000*z.values,g=10000*b.values),index=e.index).groupby(dz).last();step=max(1,len(zz)//130);zz=zz.iloc[::-step][::-1];IC[k]=[dict(date=str(a),s=float(u),g=float(v)) for a,u,v in zip(zz.index,zz.s,zz.g)]
    IT.sort(key=lambda r:-r['net'])
    os.makedirs('out',exist_ok=True);meta=[dict(label='Code du calcul',value=open(os.path.abspath(__file__)).read(),type='code',lang='python'),dict(label='Source',value='Yahoo Finance : GLD, GC=F et marchés liés')]
    w_=lambda n,rw,m=False:json.dump(dict(rows=r4(rw),meta=meta if m else meta[1:]),open(f'out/{n}.json','w'),ensure_ascii=False,allow_nan=False,separators=(',',':'))
    w_('strategies',rows,True);w_('intraday',IT);w_('annees',Y);w_('reglages',SE);w_('ailleurs',MK)
    cu=pd.DataFrame(CU);w_('courbes',[{'date':str(i.end_time.date()),**{k:round(float(v)) for k,v in r.items() if v==v}} for i,r in cu.iterrows()])
    w_('courbesintra',[dict(id=k,**p) for k,v in IC.items() for p in v])
    # graphiques en chandeliers
    ch=[]
    m5=D['M5'];h1=D['H1']
    def rs(x,rule):return x.resample(rule).agg(dict(open='first',high='max',low='min',close='last')).dropna()
    for tf,x in(('5 min',m5.tail(700)),('15 min',rs(m5,'15min').tail(700)),('1 h',h1.tail(700)),('4 h',rs(h1,'4h').tail(700)),('1 j',spot.tail(900)),('1 sem.',rs(spot,'W-FRI').tail(700))):
        x=x.copy();x['high']=x[['open','high','low','close']].max(axis=1);x['low']=x[['open','high','low','close']].min(axis=1)
        ch+=[dict(tf=tf,t=i.strftime('%Y-%m-%dT%H:%MZ'),o=round(a,1),h=round(b,1),l=round(e,1),c=round(g,1)) for i,a,b,e,g in zip(x.index,x.open,x.high,x.low,x.close)]
    w_('bougies',ch)
    # faits sur l'or
    G_=d.close;r=G_.pct_change();P0=m5.close.iloc[-1];gc=spot.close;ref=lambda n:gc[:gc.index[-1]-pd.Timedelta(days=n)].iloc[-1];pk=gc.cummax()
    a14=atr(spot.assign(high=spot[['open','high','low','close']].max(axis=1),low=spot[['open','high','low','close']].min(axis=1)),14).iloc[-1]
    day=m5.index[-1].strftime('%Y-%m-%dT%H:%MZ');prev=D['GC'].close;prev=prev[prev.index<pd.Timestamp(m5.index[-1].date())].iloc[-1]
    n_up=sum(1 for x in rows if x['kind']=='jour' and x.get('now') is not None and x['now']>.05 and x['fam'] in(T,));n_t=sum(1 for x in rows if x['fam']==T)
    w_('or',[dict(price=float(P0),at=day,computed=now.strftime('%Y-%m-%dT%H:%MZ'),lastday=str(d.index[-1].date()),start=str(s0.date()),d1=P0/prev-1,w1=P0/ref(7)-1,m1=P0/ref(30)-1,y1=P0/ref(365)-1,y5=P0/ref(1826)-1,high=float(spot.high.max()),highdate=str(spot.high.idxmax().date()),fromhigh=P0/float(spot.high.max())-1,atr=float(a14),atrpct=float(a14/P0),mm200=float(gc.rolling(200).mean().iloc[-1]),mm50=float(gc.rolling(50).mean().iloc[-1]),rsi=float(rsi(gc,14).iloc[-1]),h20=float(spot.high.tail(20).max()),l20=float(spot.low.tail(20).min()),h52=float(spot.high.tail(252).max()),l52=float(spot.low.tail(252).min()),vol=float(r.tail(20).std()*252**.5),dxy=float(D['DXY'].close.iloc[-1]),tnx=float(D['TNX'].close.iloc[-1]),vix=float(D['VIX'].close.iloc[-1]),ratio=float(gc.iloc[-1]/D['SI'].close.iloc[-1]),trendup=n_up,trendall=n_t,dcaput=dca['versé'],dcaval=dca['valeur'],dcaone=dca['unique'])])
    mo=G_.groupby(G_.index.to_period('M')).last().pct_change().dropna();mo=mo[:-1] if d.index[-1].month==(d.index[-1]+pd.offsets.BDay(1)).month else mo
    w_('mois',[dict(m=i,label=FR[i-1],avg=float(x.mean()),up=float((x>0).mean()),n=len(x)) for i,x in mo.groupby(mo.index.month)])
    w_('jours',[dict(d=i,label=['Lundi','Mardi','Mercredi','Jeudi','Vendredi'][i],avg=float(x.mean()),up=float((x>0).mean()),n=len(x)) for i,x in r.dropna().groupby(r.dropna().index.dayofweek)])
    hr=h1.close.pct_change().dropna();ph=hr.index.tz_localize('UTC').tz_convert('Europe/Paris').hour;am=((h1.high-h1.low)/h1.close).reindex(hr.index)
    w_('heures',[dict(h=int(i),label=f'{i} h',range=float(am[ph==i].mean()),avg=float(hr[ph==i].mean()),n=int((ph==i).sum())) for i in range(24) if (ph==i).sum()>50])
    cr=[]
    for k,nm in(('DXY','Dollar (DXY)'),('TIP','Obligations indexées (TIP)'),('TNX','Taux américain à 10 ans'),('SPY','S&P 500'),('VIX','Peur (VIX)'),('SLV','Argent'),('GDX','Mines d’or'),('CPER','Cuivre'),('BTC','Bitcoin')):
        a=pd.concat([G_.resample('W-FRI').last(),D[k].close.resample('W-FRI').last()],axis=1).pct_change().dropna();cr.append(dict(k=k,label=nm,all=float(a.corr().iloc[0,1]),y1=float(a.tail(52).corr().iloc[0,1]),since=int(a.index[0].year)))
    w_('correlations',cr)
    # grandes baisses (futures depuis 2000)
    x=gc;dd=x/x.cummax()-1;ev_=[];i=0;v=dd.values
    while i<len(v):
        if v[i]<0:
            j=i
            while j<len(v) and v[j]<0:j+=1
            b=i+int(np.argmin(v[i:j]));ev_.append(dict(peak=str(x.index[i-1].date()),low=str(x.index[b].date()),back=str(x.index[j].date()) if j<len(v) else None,depth=float(v[b])));i=j
        i+=1
    w_('baisses',sorted(ev_,key=lambda e:e['depth'])[:8])
    lh=gc.groupby(gc.index.to_period('M')).last();w_('historique',[dict(date=str(i.end_time.date()),p=round(float(z),1)) for i,z in lh.items()])
    # prix mensuel depuis 1833 (domaine public, datasets/gold-prices) ; facultatif
    try:
        q=pd.read_csv(io.StringIO(subprocess.run(['curl','-sSfL','-m','30','https://raw.githubusercontent.com/datasets/gold-prices/main/data/monthly-processed.csv'],capture_output=True,text=True,check=True).stdout));assert len(q)>2000;w_('siecles',[dict(date=str(a)[:10],p=float(b)) for a,b in zip(q.Date,q.Price)])
    except Exception as e:print('serie longue absente',e)
    # controles
    assert len(rows)>80 and abs(P0/gc.iloc[-1]-1)<.15 and (pd.Timestamp.now()-d.index[-1]).days<8,'controle de coherence'
    print('OK',len(rows),'journalieres',len(IT),'intraday, or =',P0,day,'cloture',d.index[-1].date());return rows,IT
if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else None)
