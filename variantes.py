#!/usr/bin/env python3
"""Teste toutes les variantes des strategies sur l'or, sur un long historique intraday (2008 a aujourd'hui).
Usage : python3 variantes.py [dossier_cache]  -> out/var/*.json
Sources : archives publiques XAU/USD 1 minute (GitHub), fin de serie completee par Yahoo Finance.
Signal a la cloture d'une bougie, position prise a cette cloture. Frais 0,01 % par ordre,
0,05 % autour de la cloture de New York (17 h), quand l'ecart achat-vente s'elargit."""
import numpy as np,pandas as pd,sys,os,io,json,zipfile,subprocess,time,concurrent.futures as cf,itertools,warnings
warnings.filterwarnings('ignore')
from numba import njit
import gold as g0
COST=1e-4;COST_NY=5e-4;START='2008-01-01';START_D='2001-09-01';SPLIT='2019-01-01';START_L='1992-07-01';PPY=252.
EPOQUES=()   # (avant telle date, frais multiplies par) : l'ecart achat-vente etait plus large autrefois
ARCH=['2004-2009','2010-2014','2015-2019','2020-2025']
# ================= donnees
def archive(y):
    u=f'https://codeload.github.com/parshant65-lang/Gold-XAUUSD-1m-{y}-Historical-Data/zip/HEAD'
    r=subprocess.run(['curl','-sSfL','-m','300','--retry','3',u],capture_output=True)
    if r.returncode:raise SystemExit('Archive indisponible '+y)
    Z=zipfile.ZipFile(io.BytesIO(r.stdout));L=[pd.read_csv(io.BytesIO(Z.read(n)),usecols=['timestamp','open','high','low','close','volume']) for n in sorted(Z.namelist()) if n.endswith('.csv')]
    d=pd.concat(L);d.index=pd.to_datetime(d.timestamp,unit='ms').astype('datetime64[ns]');return d.drop(columns='timestamp').astype(float)
def conv(d,tz):
    i=d.index.tz_localize(tz,ambiguous='NaT',nonexistent='NaT').tz_convert('UTC').tz_localize(None);d=d.copy();d.index=i;return d[i.notna()]
def horaires(d,H):
    """Les archives annoncent UTC mais suivent d'autres fuseaux : Paris jusqu'a avril 2011, Athenes ensuite, puis variable selon les jours."""
    d=d[START:];a=conv(d[:'2011-04-30'],'Europe/Paris');b=conv(d['2011-05-01':'2024-08-31'],'Europe/Athens');hr=np.log(H).diff();L=[a,b];x=d['2024-09-01':];pk=2
    for day,v in x.groupby(x.index.normalize()):
        best={}
        for k in(0,2,3):
            e=v.close.copy();e.index=e.index-pd.Timedelta(hours=k);j=pd.concat([np.log(e.resample('h').last()).diff(),hr],axis=1,join='inner').dropna()
            if len(j)>8:best[k]=j.corr().iloc[0,1]
        if best and max(best.values())>.8:pk=max(best,key=best.get)
        elif len(v)>300:continue
        v=v.copy();v.index=v.index-pd.Timedelta(hours=pk);L.append(v)
    d=pd.concat(L).sort_index();return d[~d.index.duplicated()]
def propre(d):
    hi=d[['open','close']].max(axis=1);lo=d[['open','close']].min(axis=1);d=d.copy();d['high']=np.minimum(d.high,hi*1.01);d['low']=np.maximum(d.low,lo*.99)
    c=d.close;m=((c/c.shift()-1).abs()>.015)&((c.shift(-1)/c-1).abs()>.015)&((c.shift(-1)/c.shift()-1).abs()<.004);return d[~m]
AG=dict(open='first',high='max',low='min',close='last',volume='sum')
def donnees(cache):
    Y=dict([g0.fetch(('M5','GC=F','5m','60d')),g0.fetch(('H1','GC=F','1h','730d')),g0.fetch(('D','GC=F','1d',None))])
    p=cache+'/m5.pkl';q=cache+'/yahoo5.pkl';base=None;minute=None
    try:
        with cf.ThreadPoolExecutor(2) as e:d=pd.concat(list(e.map(archive,ARCH))).sort_index()
        d=propre(horaires(d[~d.index.duplicated()],Y['H1'].close));minute=d;base=d.resample('5min').agg(AG).dropna();base.to_pickle(p)
    except (SystemExit,Exception) as e:
        print('archives :',e)
        if not os.path.exists(p):raise SystemExit('Pas d\'historique')
        base=pd.read_pickle(p)
    y=Y['M5'].astype(float)
    if os.path.exists(q):y=pd.concat([pd.read_pickle(q),y]);y=y[~y.index.duplicated(keep='last')].sort_index()
    y=y[y.index.second==0][:pd.Timestamp.utcnow().tz_localize(None)-pd.Timedelta('5min')];y.to_pickle(q);end=base.index[-1];t=y[y.index>end];ref=y[:end].close
    if len(t):
        k=base.close.iloc[-1]/(ref.iloc[-1] if len(ref) and end-ref.index[-1]<pd.Timedelta('3h') else t.open.iloc[0]);t=t.copy();t[['open','high','low','close']]*=k
        t['volume']*=base.volume.tail(20000).median()/max(1,t.volume.replace(0,np.nan).median());base=pd.concat([base,t.fillna(0)])
    # cotation quotidienne depuis 1991 (date australienne : un jour d'avance sur New York)
    q=cache+'/perth.pkl';r=subprocess.run(['curl','-sSfL','-m','60','--retry','3','https://raw.githubusercontent.com/devtomas22/daily-metal-history/HEAD/data/perth_gold_historic.csv'],capture_output=True,text=True)
    if r.returncode==0:
        L=pd.read_csv(io.StringIO(r.stdout),index_col=0,parse_dates=True).usd_mid;L.index=L.index-pd.Timedelta(days=1);L=L[L.index.dayofweek<5].astype(float);assert len(L)>5000;L.to_pickle(q)
    else:L=pd.read_pickle(q)
    return base,Y['D'],L,minute
TF=[('M1',1),('M3',3),('M5',5),('M15',15),('M30',30),('H1',60),('H4',240),('D1',1440),('DL',1441)]
CLOTURE=('prixma','croisma','triplema','macd','donchian','bollcass','bollreb','squeeze','rsireb','rsitend','mom','trix','hull','kama','suite','divergence','mois','combo')
def courtes(m):
    """bougies de 1 et 3 minutes, sur la meme horloge que les autres (New York + 7 h) ; elles s'arretent a la fin des archives a la minute"""
    z=m[AG.keys()].copy();z.index=m.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)+pd.Timedelta(hours=7);z=z[~z.index.duplicated()].sort_index().astype(float)
    return dict(M1=z,M3=z.resample('3min').agg(AG).dropna())
def bougies(m5,D,L):
    ny=m5.index.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None);z=m5.copy();z.index=ny+pd.Timedelta(hours=7);z=z[~z.index.duplicated()].sort_index();O={}
    for n,k in TF[:-1]:
        if k<5:continue
        d=z if k==5 else z.resample(f'{k}min').agg(AG).dropna()
        if k==1440:
            d=d[d.index.dayofweek<5];o=D[START_D:][:d.index[0]-pd.Timedelta(days=1)];o=D[D.index<d.index[0]].copy();r=d.open.iloc[0]/o.close.iloc[-1];o[['open','high','low','close']]*=r;o['high']=o[['open','high','close']].max(axis=1);o['low']=o[['open','low','close']].min(axis=1);d=pd.concat([o,d]);d=d if z.index[-1].hour==23 and z.index[-1].minute>=50 else d[:-1]
        O[n]=d.astype(float)
    d=O['D1'].close;x=L[L.index<d.index[0]];c=pd.concat([x*(d.iloc[0]/x.iloc[-1] if abs(d.iloc[0]/x.iloc[-1]-1)<.03 else 1),d]);o=c.shift().fillna(c.iloc[0]);O['DL']=pd.DataFrame(dict(open=o,high=np.maximum(o,c),low=np.minimum(o,c),close=c,volume=0.))
    return O
# ================= briques numba (fenetres sans regard vers le futur)
J=njit(cache=True)
@J
def ema(x,n):
    a=2/(n+1);o=np.empty(len(x));o[0]=x[0]
    for i in range(1,len(x)):o[i]=o[i-1]+a*(x[i]-o[i-1])
    return o
@J
def rma(x,n):
    o=np.empty(len(x));o[0]=x[0]
    for i in range(1,len(x)):o[i]=o[i-1]+(x[i]-o[i-1])/n
    return o
@J
def sma(x,n):
    o=np.full(len(x),np.nan);s=0.
    for i in range(len(x)):
        s+=x[i]
        if i>=n:s-=x[i-n]
        if i>=n-1:o[i]=s/n
    return o
@J
def std(x,n):
    o=np.full(len(x),np.nan)
    m=x[0];s=0.;q=0.
    for i in range(len(x)):
        v=x[i]-m;s+=v;q+=v*v
        if i>=n:
            u=x[i-n]-m;s-=u;q-=u*u
        if i>=n-1:o[i]=np.sqrt(max(q/n-(s/n)**2,0.)*n/(n-1))
        if i%5000==4999 and i>=n:
            m=x[i];s=0.;q=0.
            for j in range(i-n+1,i+1):
                v=x[j]-m;s+=v;q+=v*v
    return o
@J
def ext(x,n,sg):
    """max glissant (sg=1) ou min (sg=-1), file monotone"""
    N=len(x);o=np.full(N,np.nan);d=np.empty(N,np.int64);a=0;b=0
    for i in range(N):
        while b>a and sg*x[d[b-1]]<=sg*x[i]:b-=1
        d[b]=i;b+=1
        if d[a]<=i-n:a+=1
        if i>=n-1:o[i]=x[d[a]]
    return o
@J
def argext(x,n,sg):
    N=len(x);o=np.zeros(N);d=np.empty(N,np.int64);a=0;b=0
    for i in range(N):
        while b>a and sg*x[d[b-1]]<=sg*x[i]:b-=1
        d[b]=i;b+=1
        if d[a]<=i-n:a+=1
        o[i]=i-d[a]
    return o
def sh(x,k=1):
    o=np.full(len(x),np.nan);o[k:]=x[:-k];return o
@J
def etat(ba,bx,sa,sx):
    """achat sur ba, sortie sur bx ; vente sur sa, sortie sur sx"""
    o=np.zeros(len(ba),np.int8);p=0
    for i in range(len(ba)):
        if p==1 and bx[i]:p=0
        if p==-1 and sx[i]:p=0
        if ba[i]:p=1
        elif sa[i]:p=-1
        o[i]=p
    return o
@J
def tenir(b,s,n):
    o=np.zeros(len(b),np.int8);p=0;k=0
    for i in range(len(b)):
        if k>0:
            k-=1
            if k==0:p=0
        if b[i]:p=1;k=n
        elif s[i]:p=-1;k=n
        o[i]=p
    return o
def sg(a,b):return np.where(np.isnan(a)|np.isnan(b),0,np.sign(a-b)).astype(np.int8)
@J
def supert(h,l,c,a,m):
    N=len(c);o=np.zeros(N,np.int8);u=(h[0]+l[0])/2+m*a[0];b=(h[0]+l[0])/2-m*a[0];t=1
    for i in range(1,N):
        x=(h[i]+l[i])/2;nu=x+m*a[i];nb=x-m*a[i]
        if c[i-1]<=u:nu=min(nu,u)
        if c[i-1]>=b:nb=max(nb,b)
        if c[i]>u:t=1
        elif c[i]<b:t=-1
        u=nu;b=nb;o[i]=t
    return o
@J
def psar(h,l,af0,mx):
    N=len(h);o=np.zeros(N,np.int8);up=True;s=l[0];e=h[0];af=af0
    for i in range(1,N):
        s+=af*(e-s);j=max(0,i-2)
        if up:
            s=min(s,l[i-1],l[j])
            if l[i]<s:up=False;s=e;e=l[i];af=af0
            elif h[i]>e:e=h[i];af=min(mx,af+af0)
        else:
            s=max(s,h[i-1],h[j])
            if h[i]>s:up=True;s=e;e=h[i];af=af0
            elif l[i]<e:e=l[i];af=min(mx,af+af0)
        o[i]=1 if up else -1
    return o
@J
def kama(c,n):
    N=len(c);a=c.copy();v=0.
    for i in range(1,N):
        v+=abs(c[i]-c[i-1])
        if i>n:v-=abs(c[i-n]-c[i-n-1])
        er=abs(c[i]-c[i-n])/v if i>=n and v>1e-12 else 0.
        a[i]=a[i-1]+(er*(2/3-2/31)+2/31)**2*(c[i]-a[i-1])
    return a
@J
def heikin(o,h,l,c,n):
    N=len(c);r=np.zeros(N,np.int8);ho=o[0];hc=c[0];k=0;p=0
    for i in range(1,N):
        ho=(ho+hc)/2;hc=(o[i]+h[i]+l[i]+c[i])/4;s=1 if hc>ho else -1;k=k+s if k*s>0 else s
        if abs(k)>=n:p=s
        r[i]=p
    return r
@J
def fvg(h,l,c,a,q,n):
    """vide de liquidite : retour dans la zone, tenu n bougies"""
    N=len(c);b=np.zeros(N,np.bool_);s=b.copy();bl=bh=sl=sh=0.;bi=si=-10**9
    for i in range(2,N):
        if l[i]>h[i-2]+q*a[i]:bl=h[i-2];bh=l[i];bi=i
        elif i-bi<=50 and l[i]<=bh:
            if c[i]>bl:b[i]=True
            bi=-10**9
        if h[i]<l[i-2]-q*a[i]:sh=l[i-2];sl=h[i];si=i
        elif i-si<=50 and h[i]>=sl:
            if c[i]<sh:s[i]=True
            si=-10**9
    return b,s
@J
def oblock(o,h,l,c,a,q):
    N=len(c);b=np.zeros(N,np.bool_);s=b.copy();bi=si=-10**9;bl=bh=sl=sh=0.
    for i in range(7,N):
        if c[i]-c[i-3]>q*a[i]:
            for j in range(i-3,i-7,-1):
                if c[j]<o[j]:bl=l[j];bh=h[j];bi=i;break
        elif i-bi<=60 and i-bi>1 and l[i]<=bh:
            if c[i]>bl:b[i]=True
            bi=-10**9
        if c[i-3]-c[i]>q*a[i]:
            for j in range(i-3,i-7,-1):
                if c[j]>o[j]:sl=l[j];sh=h[j];si=i;break
        elif i-si<=60 and i-si>1 and h[i]>=sl:
            if c[i]<sh:s[i]=True
            si=-10**9
    return b,s
@J
def struct_(h,l,c,k):
    N=len(c);r=np.zeros(N,np.int8);H=np.nan;L=np.nan;p=0
    for i in range(2*k,N):
        j=i-k;a=True;b=True
        for m in range(j-k,i+1):
            if h[m]>h[j]:a=False
            if l[m]<l[j]:b=False
        if a:H=h[j]
        if b:L=l[j]
        if c[i]>H:p=1
        elif c[i]<L:p=-1
        r[i]=p
    return r
@J
def fibo(h,l,c,n,lv,a):
    """repli de lv dans la derniere impulsion de n bougies"""
    N=len(c);b=np.zeros(N,np.bool_);s=b.copy();lb=ls=-1
    for i in range(n,N):
        ih=i-n;il=i-n
        for j in range(i-n,i+1):
            if h[j]>=h[ih]:ih=j
            if l[j]<=l[il]:il=j
        R=h[ih]-l[il]
        if R<4*a[i]:continue
        if il<ih and i-ih>=2 and ih!=lb and l[i]<=h[ih]-lv*R and c[i]>l[il]:b[i]=True;lb=ih
        if ih<il and i-il>=2 and il!=ls and h[i]>=l[il]+lv*R and c[i]<h[ih]:s[i]=True;ls=il
    return b,s
@J
def orb(mn,day,h,l,c,t0,rg,dur,mode):
    """ouverture t0 (minutes NY+7h), amplitude rg minutes, sortie dur minutes apres"""
    N=len(c);o=np.zeros(N,np.int8);cur=-1;hi=lo=0.;p=0;done=False;n=0
    for i in range(N):
        if day[i]!=cur:cur=day[i];p=0;done=False;n=0;hi=-1e18;lo=1e18
        t=mn[i]-t0
        if 0<=t<rg:hi=max(hi,h[i]);lo=min(lo,l[i]);n+=1
        elif rg<=t<rg+dur-5 and n>0:
            if not done:
                if c[i]>hi:p=mode;done=True
                elif c[i]<lo:p=-mode;done=True
        elif t>=rg+dur-5:p=0
        o[i]=p
    return o
@J
def vwap(day,h,l,c,v):
    N=len(c);w=np.empty(N);sd=np.empty(N);cur=-1;a=b=q=0.
    for i in range(N):
        if day[i]!=cur:cur=day[i];a=b=q=0.;m0=c[i]
        p=(h[i]+l[i]+c[i])/3-m0;u=v[i]+1;a+=p*u;b+=u;q+=p*p*u;w[i]=m0+a/b;sd[i]=np.sqrt(max(q/b-(a/b)**2,0.))
    return w,sd
# ================= simulation
@J
def simule(o,h,l,c,a,s,dr,flt,tr,stop,tgt,cost,day,nd,s0):
    """renvoie rendements journaliers nets et bruts, et statistiques de trades"""
    N=len(c);rn=np.zeros(nd);rb=np.zeros(nd);p=0;eq=1.;eb=1.;en=1.;eb0=1.;cur=day[s0];nt=0;w=0;gw=0.;gl=0.;exb=0;te=1.;blk=0;st=0.;tg=0.;ent=0.
    for i in range(s0+1,N):
        if day[i]!=cur:
            rn[cur]=eq/en-1;rb[cur]=eb/eb0-1;en=eq;eb0=eb;cur=day[i]
        # signal connu a la cloture i-1
        q=s[i-1]
        if dr==1 and q<0:q=0
        elif dr==-1 and q>0:q=0
        if flt and q*tr[i-1]<0:q=0
        if blk!=0:
            if q==blk:q=0
            else:blk=0
        if q!=p:
            if p!=0:
                eq*=1-cost[i-1];x=eq/te-1;nt+=1
                if x>0:w+=1;gw+=x
                else:gl-=x
            if q!=0:
                te=eq;eq*=1-cost[i-1];ent=c[i-1];st=ent-q*stop*a[i-1];tg=ent+q*tgt*a[i-1]
            p=q
        if p!=0:
            exb+=1;px=c[i];out=False
            if stop>0:
                if p==1 and l[i]<=st:px=min(st,o[i]);out=True
                elif p==-1 and h[i]>=st:px=max(st,o[i]);out=True
                elif tgt>0 and p==1 and h[i]>=tg:px=max(tg,o[i]);out=True
                elif tgt>0 and p==-1 and l[i]<=tg:px=min(tg,o[i]);out=True
            r=1+p*(px/c[i-1]-1);eq*=r;eb*=r
            if eq<1e-6:eq=1e-6
            if eb<1e-6:eb=1e-6
            if out:
                eq*=1-cost[i];x=eq/te-1;nt+=1
                if x>0:w+=1;gw+=x
                else:gl-=x
                blk=p;p=0
    rn[cur]=eq/en-1;rb[cur]=eb/eb0-1
    return rn,rb,nt,w,gw,gl,exb/(N-s0)
@J
def bilan_(r,yr,ny,k0,ppy):
    n=len(r);m=0.;q=0.;e=1.;pk=1.;dd=0.;Y=np.ones(ny);m1=q1=m2=q2=0.
    for i in range(n):
        x=r[i];m+=x;q+=x*x;e*=1+x;Y[yr[i]]*=1+x;pk=max(pk,e);dd=min(dd,e/pk-1)
        if i<k0:m1+=x;q1+=x*x
        else:m2+=x;q2+=x*x
    def_=lambda a,b,k:(a/k)/np.sqrt(max(b/k-(a/k)**2,1e-14))*np.sqrt(ppy)
    return def_(m,q,n),def_(m1,q1,k0),def_(m2,q2,n-k0),e,dd,Y-1
def bilan(r,yr,ny,k0):return bilan_(r,yr,ny,k0,PPY)
# ================= familles : (cle, nom, pages liees, reglages, texte) ; signal(B,*reglages) -> -1/0/1
def epoque(ix):
    m=np.ones(len(ix))
    for d,x in EPOQUES[::-1]:m[ix<pd.Timestamp(d)]=x
    return m
def frais(mn,k,ix):
    f=mn+k;return np.where((f>=1425)|(f<=90),COST_NY,COST)*epoque(ix)
class Bk:
    def __init__(s,d,k):
        s.o,s.h,s.l,s.c,s.v=[d[x].values.astype(np.float64) for x in('open','high','low','close','volume')];s.k=k;s.ix=d.index;pc=np.r_[s.c[0],s.c[:-1]];s.tr=np.maximum(s.h-s.l,np.maximum(abs(s.h-pc),abs(s.l-pc)));s.a=rma(s.tr,14);s.C={}
        dy=d.index.normalize();s.day=np.unique(dy,return_inverse=True)[1].astype(np.int64);s.mn=(d.index.hour*60+d.index.minute).values.astype(np.int64);s.dates=np.unique(dy)
        s.trend=sg(s.c,sma(s.c,200));s.cost=frais(s.mn,k,d.index)
    def m(s,f,*a):
        k=(f.__name__,)+tuple(id(x) if isinstance(x,np.ndarray) else x for x in a)
        if k not in s.C:
            if len(s.C)>max(6,min(60,1e8//len(s.c))):s.C.clear()
            s.C[k]=f(*a)
        return s.C[k]
    def ma(s,t,n):return s.m(ema if t=='EMA' else sma,s.c,n)
FAM={}
def fam(k,nom,liens,noms,grille,texte,tfs=None,reb=False):
    def z(fn):FAM[k]=dict(nom=nom,liens=liens,noms=noms,grille=list(grille),texte=texte,fn=fn,tfs=tfs);return fn
    return z
P=itertools.product;HOLD=(3,5,10,20)
N0=lambda x:np.nan_to_num(x)>0
@fam('prixma','Prix et moyenne mobile',['mm50','mm200','mm200ls'],['Type','Longueur'],P(('SMA','EMA'),(5,8,10,13,20,30,50,75,100,150,200,250,300,400)),'Achat quand le cours clôture au-dessus de la moyenne, vente quand il clôture dessous.')
def _(B,t,n):return sg(B.c,B.ma(t,n))
@fam('croisma','Croisement de deux moyennes',['golden','ema921','ema2050','macd0','i_ema1h','i_scalpema'],['Type','Rapide','Lente'],[(t,a,b) for t,a,b in P(('SMA','EMA'),(3,5,8,9,10,12,15,20,30,50,100),(10,13,20,21,26,30,50,100,150,200,300)) if a<b*.8],'Achat quand la moyenne rapide passe au-dessus de la lente, vente au croisement inverse.')
def _(B,t,a,b):return sg(B.ma(t,a),B.ma(t,b))
@fam('triplema','Trois moyennes alignées',['ema3'],['Type','Courte','Moyenne','Longue'],[(t,)+x for t in('SMA','EMA') for x in((5,10,20),(5,13,34),(8,21,55),(10,20,50),(10,30,100),(20,50,100),(20,50,200),(50,100,200))],'Achat quand les trois moyennes sont rangées de la plus courte à la plus longue, vente quand l’ordre est inversé.')
def _(B,t,a,b,c):
    x,y=sg(B.ma(t,a),B.ma(t,b)),sg(B.ma(t,b),B.ma(t,c));return np.where(x==y,x,0).astype(np.int8)
@fam('macd','MACD',['macd','i_macd1h'],['Rapide','Lente','Signal'],P((5,8,12,19),(21,26,35,39,50),(5,9,13)),'Achat quand le MACD passe au-dessus de sa ligne de signal, vente dans l’autre sens.')
def _(B,a,b,s):
    m=B.ma('EMA',a)-B.ma('EMA',b);return sg(m,ema(m,s))
@fam('donchian','Cassure de canal (Donchian, Tortues)',['donchian20','donchian55','tortue'],['Entrée','Sortie'],[(n,max(2,int(n*r))) for n in(5,10,15,20,30,40,55,80,100,150,200,300) for r in(.25,.5,1)],'Achat sur un plus haut des dernières bougies, sortie sur un plus bas plus court. Vente en miroir.')
def _(B,n,m):return etat(B.c>=B.m(ext,B.c,n,1),B.c<=B.m(ext,B.c,m,-1),B.c<=B.m(ext,B.c,n,-1),B.c>=B.m(ext,B.c,m,1))
BG=list(P((10,20,30,50,100,200),(1.,1.5,2.,2.5,3.)))
def bandes(B,n,k,t):
    if t=='b':m=B.m(sma,B.c,n);s=k*B.m(std,B.c,n)
    else:m=B.m(ema,B.c,n);s=k*B.m(rma,B.tr,n)
    return m,m+s,m-s
def cass(B,n,k,t):
    m,u,l=bandes(B,n,k,t);return etat(B.c>u,B.c<m,B.c<l,B.c>m)
def reb(B,n,k,t):
    m,u,l=bandes(B,n,k,t);return etat(B.c<l,B.c>m,B.c>u,B.c<m)
fam('bollcass','Bollinger, cassure',['bollcass'],['Longueur','Écarts-types'],BG,'Achat quand le cours clôture au-dessus de la bande haute, sortie à la moyenne. Vente en miroir.')(lambda B,n,k:cass(B,n,k,'b'))
fam('bollreb','Bollinger, rebond',['bollreb','zscore','i_scalpboll'],['Longueur','Écarts-types'],BG,'Achat quand le cours clôture sous la bande basse, sortie à la moyenne. Vente en miroir.')(lambda B,n,k:reb(B,n,k,'b'))
fam('keltcass','Keltner, cassure',['keltcass'],['Longueur','Multiple d’ATR'],BG,'Comme Bollinger en cassure, mais avec des bandes calculées sur l’amplitude moyenne.')(lambda B,n,k:cass(B,n,k,'k'))
fam('keltreb','Keltner, rebond',['keltreb'],['Longueur','Multiple d’ATR'],BG,'Comme Bollinger en rebond, mais avec des bandes calculées sur l’amplitude moyenne.')(lambda B,n,k:reb(B,n,k,'k'))
@fam('squeeze','Compression puis cassure (squeeze)',['squeeze'],['Longueur','Écarts-types'],P((10,20,30,50),(1.5,2.,2.5)),'Achat ou vente à la sortie des bandes de Bollinger, seulement si elles étaient très resserrées juste avant.')
def _(B,n,k):
    m,u,l=bandes(B,n,k,'b');w=(u-l)/m;t=np.nan_to_num(w,nan=9.)<=ext(np.nan_to_num(w,nan=9.),120,-1)*1.15;t=ext(t.astype(float),6,1)>0;return etat(t&(B.c>u),B.c<m,t&(B.c<l),B.c>m)
def rsi(B,n):
    d=np.diff(B.c,prepend=B.c[0]);u=rma(np.maximum(d,0),n);v=rma(np.maximum(-d,0),n);return 100*u/np.maximum(u+v,1e-12)
@fam('rsireb','RSI, rebond',['rsi2','rsi14','i_rsi1h','i_scalprsi','tendrepli'],['Longueur','Seuil bas','Sortie'],P((2,3,5,7,9,14,21),(5,10,15,20,25,30,35,40),('à 50','au seuil opposé')),'Achat quand le RSI passe sous le seuil bas, vente quand il dépasse le seuil opposé.')
def _(B,n,lo,x):
    r=B.m(rsi,B,n) if 0 else rsi(B,n);e=50 if x=='à 50' else 100-lo;return etat(r<lo,r>e,r>100-lo,r<100-e)
@fam('rsitend','RSI, tendance',['rsi50'],['Longueur','Seuil'],P((5,7,9,14,21,28,50),(50,55,60,65)),'Achat quand le RSI est au-dessus du seuil, vente quand il est sous le seuil opposé.')
def _(B,n,t):
    r=rsi(B,n);return etat(r>t,r<50,r<100-t,r>50)
@fam('stoch','Stochastique et Williams %R',['stoch','williams'],['Longueur','Lissage','Seuil bas','Sortie'],P((5,9,14,21,50),(1,3,5),(5,10,20,30),('à 50','au seuil opposé')),'Achat quand la clôture est tout en bas de l’amplitude récente, vente quand elle est tout en haut.')
def _(B,n,s,lo,x):
    a,b=B.m(ext,B.h,n,1),B.m(ext,B.l,n,-1);k=np.nan_to_num(100*(B.c-b)/np.maximum(a-b,1e-9),nan=50.);k=sma(k,s) if s>1 else k;e=50 if x=='à 50' else 100-lo;return etat(k<lo,k>e,k>100-lo,k<100-e)
@fam('cci','CCI',['cci'],['Longueur','Seuil','Mode'],P((10,14,20,30,50,100),(75,100,150,200),('rebond','cassure')),'Mesure l’écart du cours à sa moyenne. En rebond on achète l’excès de baisse, en cassure on achète l’excès de hausse.')
def _(B,n,t,s):
    p=(B.h+B.l+B.c)/3;m=sma(p,n);v=sma(np.abs(p-np.nan_to_num(m,nan=p[0])),n);z=np.nan_to_num((p-m)/np.maximum(.015*v,1e-9));return etat(z<-t,z>0,z>t,z<0) if s=='rebond' else etat(z>t,z<0,z<-t,z>0)
fam('supertrend','Supertrend',['supertrend','i_super1h','chandelier'],['Longueur','Multiple d’ATR'],P((5,7,10,14,21,30),(1.,1.5,2.,2.5,3.,4.,5.,6.)),'Un stop suiveur basé sur l’amplitude : achat tant que le cours reste au-dessus, vente dessous.')(lambda B,n,m:supert(B.h,B.l,B.c,B.m(rma,B.tr,n),m))
fam('sar','SAR parabolique',['sar'],['Pas','Maximum'],P((.005,.01,.02,.03,.05),(.1,.2,.3)),'Des points suivent le cours et s’en rapprochent : la position se retourne quand ils sont touchés.')(lambda B,a,m:psar(B.h,B.l,a,m))
@fam('adx','ADX et directions',['adx'],['Longueur','Force minimale'],P((7,10,14,21,28),(15,20,25,30,35)),'Achat quand la pression haussière domine et que la tendance est assez forte, vente en miroir.')
def _(B,n,t):
    u=np.diff(B.h,prepend=B.h[0]);w=-np.diff(B.l,prepend=B.l[0]);a=np.maximum(B.m(rma,B.tr,n),1e-9);p=rma(np.where((u>w)&(u>0),u,0.),n)/a;m=rma(np.where((w>u)&(w>0),w,0.),n)/a;x=rma(100*np.abs(p-m)/np.maximum(p+m,1e-9),n);return etat((p>m)&(x>t),p<m,(m>p)&(x>t),m<p)
fam('mom','Momentum',['mom1','mom3','mom12','mom12ls','regression'],['Nombre de bougies'],[(n,) for n in(1,2,3,5,8,10,15,20,30,50,63,80,100,126,150,200,252,300,400)],'Achat si le cours est plus haut qu’il y a N bougies, vente s’il est plus bas.')(lambda B,n:sg(B.c,sh(B.c,n)))
@fam('atrcass','Bougie de forte amplitude',['atrcass'],['Multiple d’ATR','Durée','Mode'],P((1.,1.5,2.,3.),HOLD,('suivre','contrer')),'Après une bougie bien plus grande que la normale, on suit ou on contre le mouvement pendant quelques bougies.')
def _(B,k,n,s):
    d=B.c-sh(B.c);a=sh(B.a);u,v=d>k*a,d<-k*a;return tenir(u,v,n) if s=='suivre' else tenir(v,u,n)
@fam('ichimoku','Ichimoku',['ichimoku'],['Tenkan','Kijun','Senkou'],((9,26,52),(7,22,44),(8,24,48),(10,30,60),(12,36,72),(20,60,120)),'Achat au-dessus du nuage avec la ligne rapide au-dessus de la lente, vente en miroir.')
def _(B,a,b,c):
    q=lambda n:(ext(B.h,n,1)+ext(B.l,n,-1))/2;t,k=q(a),q(b);x,y=sh((t+k)/2,b),sh(q(c),b);hi,lo=np.maximum(x,y),np.minimum(x,y);return etat((B.c>hi)&(t>k),B.c<k,(B.c<lo)&(t<k),B.c>k)
fam('aroon','Aroon',['aroon'],['Longueur'],[(n,) for n in(10,14,20,25,35,50,75,100,150)],'Achat si le dernier plus haut est plus récent que le dernier plus bas.')(lambda B,n:np.sign(argext(B.l,n+1,-1)-argext(B.h,n+1,1)).astype(np.int8))
fam('vortex','Vortex',['vortex'],['Longueur'],[(n,) for n in(7,10,14,21,28,50,100)],'Compare la force des mouvements haussiers et baissiers.')(lambda B,n:sg(sma(np.nan_to_num(np.abs(B.h-sh(B.l))),n),sma(np.nan_to_num(np.abs(B.l-sh(B.h))),n)))
@fam('trix','TRIX',['trix'],['Longueur'],[(n,) for n in(5,8,10,15,20,30,50)],'Une moyenne lissée trois fois : achat quand elle monte, vente quand elle baisse.')
def _(B,n):
    e=ema(ema(ema(B.c,n),n),n);return sg(e,sh(e))
@J
def wma(x,n):
    N=len(x);o=np.full(N,np.nan);W=n*(n+1)/2
    for i in range(n-1,N):
        s=0.
        for j in range(n):s+=x[i-j]*(n-j)
        o[i]=s/W
    return o
@fam('hull','Moyenne de Hull',['hull'],['Longueur'],[(n,) for n in(9,16,21,30,55,80,100,150,200)],'Une moyenne très réactive : achat quand elle monte, vente quand elle baisse.')
def _(B,n):
    x=2*wma(B.c,n//2)-wma(B.c,n);x[:n-1]=B.c[0];h=wma(x,max(2,int(round(n**.5))));return sg(h,sh(h,2))
fam('kama','Moyenne adaptative de Kaufman',['kama'],['Longueur'],[(n,) for n in(5,10,15,20,30,50,100)],'Une moyenne qui accélère en tendance et ralentit quand le marché hésite.')(lambda B,n:sg(B.c,kama(B.c,n)))
fam('heikin','Heikin-Ashi',['heikin'],['Bougies de suite'],[(n,) for n in(1,2,3,4,5,8)],'Achat après plusieurs bougies lissées haussières, vente après plusieurs baissières.')(lambda B,n:heikin(B.o,B.h,B.l,B.c,n))
@fam('sweep','Prise de liquidité (sweep)',['sweep','i_sweep1h'],['Fenêtre','Durée'],P((10,20,30,50,100,200),HOLD),'Le cours perce un ancien plus bas puis clôture au-dessus : achat. En miroir sur un plus haut : vente.')
def _(B,n,k):
    a,b=sh(B.m(ext,B.l,n,-1)),sh(B.m(ext,B.h,n,1));return tenir((B.l<a)&(B.c>a),(B.h>b)&(B.c<b),k)
fam('fvg','Fair value gap (SMC)',['fvg','i_fvg5'],['Taille minimale (ATR)','Durée'],P((.05,.1,.2,.3,.5,1.),HOLD),'Trois bougies laissent un vide ; quand le cours y revient, on prend position dans le sens du vide.')(lambda B,q,n:tenir(*fvg(B.h,B.l,B.c,B.a,q,n),n))
fam('orderblock','Order block (SMC)',['orderblock'],['Force du départ (ATR)','Durée'],P((1.,1.5,2.,2.5,3.),HOLD),'Retour sur la dernière bougie contraire avant un fort départ du cours.')(lambda B,q,n:tenir(*oblock(B.o,B.h,B.l,B.c,B.a,q),n))
fam('structure','Structure de marché (BOS, CHoCH)',['structure'],['Taille des pivots'],[(n,) for n in(2,3,5,8,13,21)],'Achat quand le dernier sommet marquant est cassé, vente quand c’est le dernier creux.')(lambda B,k:struct_(B.h,B.l,B.c,k))
@fam('support','Support et résistance',['support'],['Fenêtre','Durée'],P((20,50,100,200),HOLD),'Le cours touche un ancien plus bas sans le casser et repart : achat. En miroir sur une résistance : vente.')
def _(B,n,k):
    a,b=sh(B.m(ext,B.l,n,-1),3),sh(B.m(ext,B.h,n,1),3);return tenir((B.l<=a+.3*B.a)&(B.c>a)&(B.c>B.o),(B.h>=b-.3*B.a)&(B.c<b)&(B.c<B.o),k)
@fam('repli','Cassure puis retest',['repli'],['Fenêtre','Durée'],P((20,40,80,150),HOLD),'Un niveau est cassé, le cours revient le tester et le niveau tient : on suit la cassure.')
def _(B,n,k):
    r,s=sh(B.m(ext,B.h,n,1),10),sh(B.m(ext,B.l,n,-1),10);u=sh(ext(B.c,9,1));v=sh(ext(B.c,9,-1));return tenir((u>r)&(B.l<=r+.3*B.a)&(B.c>r),(v<s)&(B.h>=s-.3*B.a)&(B.c<s),k)
fam('fibo','Retracements de Fibonacci',['fibo'],['Fenêtre','Niveau','Durée'],P((30,60,120),(.382,.5,.618,.786),(5,10,20)),'Après une impulsion, on entre quand le cours a rendu une part précise du mouvement.')(lambda B,n,v,k:tenir(*fibo(B.h,B.l,B.c,n,v,B.a),k))
@fam('avalement','Avalement',['avalement'],['Durée'],[(n,) for n in(1,2,3,5,10,20,40)],'Une bougie recouvre entièrement le corps de la précédente, dans l’autre sens.')
def _(B,n):
    b=B.c-B.o;p=sh(b);o1,c1=sh(B.o),sh(B.c);return tenir((p<0)&(b>0)&(B.o<=c1)&(B.c>o1),(p>0)&(b<0)&(B.o>=c1)&(B.c<o1),n)
@fam('marteau','Marteau et pin bar',['marteau'],['Mèche / corps','Durée'],P((1.5,2.,3.),(1,3,5,10,20)),'Longue mèche basse : achat. Longue mèche haute : vente.')
def _(B,k,n):
    b=np.abs(B.c-B.o);r=B.h-B.l;lo=np.minimum(B.o,B.c)-B.l;hi=B.h-np.maximum(B.o,B.c);z=r>.5*B.a;return tenir(z&(lo>k*b)&(lo>.6*r),z&(hi>k*b)&(hi>.6*r),n)
@fam('etoile','Étoile du matin et du soir',['etoile'],['Durée'],[(n,) for n in(1,3,5,10,20,40)],'Grande bougie, petite pause, puis grande bougie dans l’autre sens.')
def _(B,n):
    b=(B.c-B.o)/B.a;p,q=sh(b),sh(b,2);m=sh((B.o+B.c)/2,2);return tenir((q<-.6)&(abs(p)<.3)&(b>.5)&(B.c>m),(q>.6)&(abs(p)<.3)&(b<-.5)&(B.c<m),n)
@fam('soldats','Trois soldats, trois corbeaux',['soldats'],['Durée','Mode'],P((1,3,5,10,20),('suivre','contrer')),'Trois belles bougies de suite dans le même sens.')
def _(B,n,s):
    b=(B.c-B.o)/B.a;u=(b>.3)&(sh(b)>.3)&(sh(b,2)>.3);v=(b<-.3)&(sh(b)<-.3)&(sh(b,2)<-.3);return tenir(u,v,n) if s=='suivre' else tenir(v,u,n)
@fam('doji','Doji après un mouvement',['doji'],['Mouvement (bougies)','Durée'],P((3,5,10),(1,3,5,10,20)),'Bougie d’hésitation après une baisse : achat. Après une hausse : vente.')
def _(B,m,n):
    z=(np.abs(B.c-B.o)<.1*(B.h-B.l));d=B.c-sh(B.c,m);return tenir(z&(d<-B.a),z&(d>B.a),n)
@fam('insidebar','Inside bar',['insidebar'],['Durée'],[(n,) for n in(1,2,3,5,10,20)],'Une bougie contenue dans la précédente, puis on suit le côté qui casse.')
def _(B,n):
    H,L=sh(B.h,2),sh(B.l,2);z=(sh(B.h)<H)&(sh(B.l)>L);return tenir(z&(B.c>H),z&(B.c<L),n)
@fam('nr','Plus petite amplitude (NR4, NR7)',['nr7'],['Fenêtre','Durée'],P((4,7,10,20),(1,3,5,10,20)),'Après la bougie la plus calme de la fenêtre, on suit le côté qui casse.')
def _(B,m,n):
    r=B.h-B.l;z=N0(sh((r<=ext(r,m,-1)).astype(float)));return tenir(z&(B.c>sh(B.h)),z&(B.c<sh(B.l)),n)
@fam('suite','Séries de hausses ou de baisses',['baisse3','double7'],['Bougies de suite','Durée','Mode'],P((2,3,4,5,6,8),(1,3,5,10),('contrer','suivre')),'Après plusieurs clôtures de suite dans le même sens, on contre ou on suit la série.')
def _(B,m,n,s):
    d=np.sign(np.diff(B.c,prepend=B.c[0]));u=sma(d,m)>=.999;v=sma(d,m)<=-.999;return tenir(v,u,n) if s=='contrer' else tenir(u,v,n)
@fam('ibs','Clôture en bas ou en haut de bougie (IBS)',['ibs'],['Seuil'],[(x,) for x in(.05,.1,.15,.2,.25,.3,.4)],'Achat après une clôture tout en bas de la bougie, vente après une clôture tout en haut.')
def _(B,t):
    i=(B.c-B.l)/np.maximum(B.h-B.l,1e-9);i[B.h==B.l]=.5;return etat(i<t,i>.5,i>1-t,i<.5)
@fam('divergence','Divergence RSI',['divergence'],['Fenêtre','Durée'],P((10,20,40,80),HOLD),'Le cours fait un nouvel extrême, mais le RSI ne le confirme pas.')
def _(B,m,n):
    r=rsi(B,14);k=m//2;a=(B.c<=ext(B.c,m,-1))&(r>sh(ext(r,m,-1),k)+3)&(B.c<sh(ext(B.c,m,-1),k));b=(B.c>=ext(B.c,m,1))&(r<sh(ext(r,m,1),k)-3)&(B.c>sh(ext(B.c,m,1),k));return tenir(a,b,n)
@fam('volpic','Pic d’activité',['volpic'],['Multiple du volume','Durée','Mode'],P((2.,3.,5.),HOLD,('suivre','contrer')),'Bougie avec bien plus d’échanges que d’habitude : on suit ou on contre son sens. Le volume compte le nombre de cotations.')
def _(B,k,n,s):
    z=B.v>k*np.nan_to_num(sma(B.v,50),nan=1e18);u,v=z&(B.c>B.o),z&(B.c<B.o);return tenir(u,v,n) if s=='suivre' else tenir(v,u,n)
@fam('obv','OBV, volume cumulé',['obv','cmf','mfi'],['Longueur'],[(n,) for n in(10,20,30,50,100,200)],'Le volume est ajouté les bougies de hausse et retiré les bougies de baisse, puis comparé à sa moyenne.')
def _(B,n):
    o=np.cumsum(np.sign(np.diff(B.c,prepend=B.c[0]))*B.v);return sg(o,ema(o,n))
INTRA=('M1','M3','M5','M15','M30','H1')
@fam('vwap','VWAP de la journée',['i_vwap','vwap20'],['Écart (écarts-types)','Mode'],P((0.,.5,1.,1.5,2.,2.5,3.),('rebond','tendance')),'Prix moyen de la journée pondéré par l’activité. En rebond on parie sur le retour, en tendance on suit l’écart.',INTRA)
def _(B,k,s):
    w,d=B.m(vwap,B.day,B.h,B.l,B.c,B.v);z=B.mn>=60;u,l=z&(B.c>w+k*d),z&(B.c<w-k*d)
    return etat(l,B.c>=w,u,B.c<=w) if s=='rebond' else etat(u,B.c<w,l,B.c>w)
@fam('pivot','Points pivots de la veille',['pivot'],['Niveau','Durée'],[('au-dessus du pivot',0)]+list(P(('rebond S1/R1','cassure S1/R1'),(6,12,24))),'Niveaux calculés avec le plus haut, le plus bas et la clôture de la veille.',INTRA)
def _(B,q,n):
    H=np.full(B.day[-1]+1,-1e18);L=-H;np.maximum.at(H,B.day,B.h);np.minimum.at(L,B.day,B.l);C=np.zeros(len(H));C[B.day]=B.c;p=sh((H+L+C)/3);p,H,L=p[B.day],sh(H)[B.day],sh(L)[B.day]
    if n==0:return sg(B.c,p)
    r,s=2*p-L,2*p-H
    return tenir((B.l<=s)&(B.c>s),(B.h>=r)&(B.c<r),n) if q[0]=='r' else tenir((B.c>r)&(sh(B.c)<=r),(B.c<s)&(sh(B.c)>=s),n)
@fam('rond','Chiffres ronds',[],['Pas ($)','Durée','Mode'],P((10,25,50,100),(5,10,20),('rebond','cassure')),'Beaucoup d’ordres sont placés sur les prix ronds : on joue le rebond ou la cassure.')
def _(B,k,n,s):
    p=sh(B.c);dn=np.floor(np.nan_to_num(p,nan=1.)/k)*k;up=dn+k;return tenir((B.l<=dn)&(B.c>dn),(B.h>=up)&(B.c<up),n) if s=='rebond' else tenir(B.c>up,B.c<dn,n)
MK={'Tokyo (1 h, heure de Paris)':120,'Londres (9 h)':600,'COMEX (14 h 20)':920,'Bourse de New York (15 h 30)':990}
@fam('orb','Cassure d’ouverture (ORB) et range asiatique',['i_orb','i_londres'],['Ouverture','Amplitude (min)','Durée (min)','Mode'],P(MK,(15,30,60,120),(60,120,240,360),('cassure','contre la cassure')),'On note le plus haut et le plus bas des premières minutes d’un marché, puis on suit (ou on contre) la première cassure. Une position par jour.',('M5',))
def _(B,m,r,d,s):return orb(B.mn,B.day,B.h,B.l,B.c,MK[m],r,min(d,1435-MK[m]-r),1 if s=='cassure' else -1)
@fam('asie','Cassure du range asiatique',['i_londres'],['Fin du range (Paris)','Durée (min)','Mode'],P(('8 h','9 h','10 h'),(120,240,480,600),('cassure','contre la cassure')),'On note l’amplitude de la nuit asiatique, puis on suit (ou on contre) la première cassure pendant la journée européenne.',('M5',))
def _(B,f,d,s):return orb(B.mn,B.day,B.h,B.l,B.c,0,int(f.split()[0])*60+60,d,1 if s=='cassure' else -1)
@fam('heures','Tranches horaires',['i_asie','i_londsess','i_nysess','nuit','jour'],['Entrée (Paris)','Sortie (Paris)'],[(f'{a} h',f'{b} h') for a in range(24) for b in range(24) if a!=b],'Être en position uniquement entre deux heures fixes, chaque jour.',('H1',))
def _(B,a,b):
    a,b=[(int(x.split()[0])+1)%24 for x in(a,b)];h=(B.mn//60+1)%24;return ((h>=a)&(h<b) if a<b else (h>=a)|(h<b)).astype(np.int8)
@fam('joursem','Jour de la semaine et heure',['vendredi'],['Jour','Tranche (Paris)'],P(('lundi','mardi','mercredi','jeudi','vendredi'),('journée entière','1 h à 9 h','9 h à 14 h','14 h à 18 h','18 h à 23 h')),'Être en position uniquement un jour précis, sur une tranche précise.',('H1',))
def _(B,j,t):
    dw=np.asarray((B.ix+pd.Timedelta(hours=1)).dayofweek);h=(B.mn//60+1)%24;q={'journée entière':(0,24),'1 h à 9 h':(2,10),'9 h à 14 h':(10,15),'14 h à 18 h':(15,19),'18 h à 23 h':(19,24)}[t];return ((dw==('lundi','mardi','mercredi','jeudi','vendredi').index(j))&(h>=q[0])&(h<q[1])).astype(np.int8)
@fam('mois','Mois de l’année',['automne','janvier','mai'],['Premier mois','Dernier mois'],[(a,b) for a in g0.FR for b in g0.FR],'Être en position uniquement pendant une partie de l’année.',('D1',))
def _(B,a,b):
    a,b=g0.FR.index(a)+1,g0.FR.index(b)+1;m=np.asarray(g0.nd(B.ix).month);return ((m>=a)&(m<=b) if a<=b else (m>=a)|(m<=b)).astype(np.int8)
COMBO_L=('EMA 20/50','prix et SMA 200','MACD','RSI 14 au-dessus de 50','momentum 20','Donchian 20','RSI 2 en rebond','Bollinger en rebond')
BASE={'EMA 20/50':('croisma','EMA',20,50),'prix et SMA 200':('prixma','SMA',200),'MACD':('macd',12,26,9),'Supertrend':('supertrend',10,3.),'RSI 14 au-dessus de 50':('rsitend',14,50),'momentum 20':('mom',20),'Donchian 20':('donchian',20,10),'ADX 14':('adx',14,20),'SAR':('sar',.02,.2),'RSI 2 en rebond':('rsireb',2,10,'à 50'),'Bollinger en rebond':('bollreb',20,2.),'stochastique en rebond':('stoch',14,3,20,'à 50')}
@fam('combo','Indicateurs combinés',['vote','elder','macrocombo','ia'],['Indicateur 1','Indicateur 2','Indicateur 3'],[x+('',) for x in itertools.combinations(BASE,2)]+list(itertools.combinations(BASE,3)),'On prend position seulement quand tous les indicateurs choisis donnent le même sens.')
def _(B,*n):
    r=None
    for k in n:
        if not k:continue
        s=B.C.get('base'+k)
        if s is None:s=FAM[BASE[k][0]]['fn'](B,*BASE[k][1:]);
        r=s if r is None else np.where(r==s,r,0).astype(np.int8)
    return r
DIR=[(1,'achat'),(0,'achat et vente'),(-1,'vente')];FLT=[0,1];EXI=[(0.,0.),(2.,0.),(1.5,3.),(3.,0.),(1.,1.)]
TIME=('heures','joursem','mois','orb','asie')
# ================= calcul
B_=None
def init(path):
    global B_
    O=pd.read_pickle(path);B_={n:Bk(O.pop(n),k) for (n,k) in TF}
def cadre(B,n):
    s0=int(np.searchsorted(B.ix.values,np.datetime64(START_D if n=='D1' else START_L if n=='DL' else START)));s0=max(s0,250 if n in('D1','DL') else 0);d0=B.day[s0];dt=pd.DatetimeIndex(B.dates[d0:]);yr=(dt.year-dt.year[0]).values.astype(np.int64);return s0,d0,yr,int(yr[-1])+1,int(np.searchsorted(dt.values,np.datetime64(SPLIT))),int(dt.year[0]),len(dt)
def lot(a):
    n,f,i0,i1,roll=a;B=B_[n];[x.C.clear() for m,x in B_.items() if m!=n and len(x.c)>5e5];F=FAM[f];s0,d0,yr,ny,k0,y0,nd=cadre(B,n);out=[];day=np.maximum(B.day-d0,0)
    for j in range(i0,i1):
        if n=='DL' and f=='combo' and any(x and x not in COMBO_L for x in F['grille'][j]):continue
        s=np.asarray(F['fn'](B,*F['grille'][j]),np.int8)
        if roll:
            rng=np.random.default_rng(roll);k=int(rng.integers(len(s)//10,len(s)*9//10));s=np.roll(s,k)
        for di,(dr,_) in enumerate(DIR):
            if f in('heures','joursem','mois'):
                if dr==0:continue
                s_=s*dr if dr==-1 else s
            else:s_=s
            for fl in(FLT if f not in('mois',) else [0]):
                for ei,(st,tg) in enumerate(EXI if not roll and n!='DL' else EXI[:1]):
                    rn,rb,nt,w,gw,gl,ex=simule(B.o,B.h,B.l,B.c,B.a,s_,dr,fl,B.trend,st,tg,B.cost,day,nd,s0)
                    if nt<20:
                        if not(f=='mois' and nt>=10):continue
                    q=bilan(rn,yr,ny,k0)
                    if roll:out.append(q[0]);continue
                    b=bilan(rb,yr,ny,k0)
                    out.append([j,di,fl,ei,q[0],q[1],q[2],b[0],q[3],q[4],nt,w/nt,(gw/gl if gl>0 else 9.),ex]+list(q[5]))
    return n,f,out
def taches(roll=0):
    T=[]
    for f,F in FAM.items():
        for n,k in TF:
            if F['tfs'] and n not in F['tfs'] and not(f=='mois' and n=='DL'):continue
            if n=='DL' and f not in CLOTURE:continue
            if roll and n in('M1','M3','M5','M15'):continue
            st={'M1':2,'M3':4,'M5':6,'M15':18}.get(n,60)
            for i in range(0,len(F['grille']),st):T.append((n,f,i,min(i+st,len(F['grille'])),roll))
    return T
def r_(x,k):return None if not np.isfinite(x) else round(float(x),k)
def longs(B5,H1,now):
    """rejoue les 15 strategies intraday du site sur tout l'historique"""
    O=[];C=[]
    for k,o in g0.IR.items():
        d=(B5 if o['tf']=='M5' else H1);s=o['fn'](d).values.astype(np.int8);c=d.close.values;day=np.unique(d.index.normalize(),return_inverse=True)[1].astype(np.int64);nd=int(day[-1])+1;a=np.ones(len(c));z=np.zeros(len(c),np.int8)
        rn,rb,nt,w,gw,gl,ex=simule(d.open.values,d.high.values,d.low.values,c,a,s,0,0,z,0.,0.,frais(np.asarray((lambda t:t.hour*60+t.minute)(g0.ny(d)+pd.Timedelta(hours=7))),5 if o['tf']=='M5' else 60,d.index),day,nd,0);dt=pd.DatetimeIndex(np.unique(d.index.normalize()));yr=(dt.year-dt.year[0]).values.astype(np.int64);k0=int(np.searchsorted(dt.values,np.datetime64(SPLIT)));q=bilan(rn,yr,int(yr[-1])+1,k0);b=bilan(rb,yr,int(yr[-1])+1,k0);h=np.where(True,pd.Series(c,index=day).groupby(level=0).last().values,0);hr=np.r_[h[0]/c[0]-1,h[1:]/h[:-1]-1];hq=bilan(hr,yr,int(yr[-1])+1,k0)
        O.append(dict(id=k,tf=o['tf'],start=str(dt[0].date()),end=str(dt[-1].date()),net=r_(q[3]-1,4),gross=r_(b[3]-1,4),gold=r_(hq[3]-1,4),sharpe=r_(q[0],3),sh1=r_(q[1],3),sh2=r_(q[2],3),shg=r_(b[0],3),goldsh=r_(hq[0],3),maxdd=r_(q[4],4),nb=int(nt),win=r_(w/max(nt,1),4),avgw=r_(gw/max(w,1),5),avgl=r_(-gl/max(nt-w,1),5),pf=r_(gw/gl,3),y0=int(dt.year[0]),years=[r_(x,4) for x in q[5]],gyears=[r_(x,4) for x in hq[5]]))
        e=pd.DataFrame(dict(s=1e4*np.cumprod(1+rn),g=1e4*np.cumprod(1+hr)),index=dt).resample('ME').last();C+=[dict(id=k,date=str(i.date()),s=round(x.s,1),g=round(x.g)) for i,x in e.iterrows()]
    return O,C
def grand(O,p,S,t0):
    """toutes les variantes d'un actif ; O : bougies, p : leur copie sur disque, S : dossier de sortie"""
    import multiprocessing as mp
    init(p);[lot((n,'prixma',0,1,0)) for n,_ in TF]   # compile une fois
    T=taches();res={}
    with cf.ProcessPoolExecutor(os.cpu_count(),mp_context=mp.get_context('fork')) as ex:
        for n,f,o in ex.map(lot,T,chunksize=1):res.setdefault(f,[]).extend([[n]+x for x in o])
        print('variantes',sum(map(len,res.values())),round(time.time()-t0),flush=True)
        luck=[]
        for r in range(1,21):luck.append(max(max(o,default=0) for _,_,o in ex.map(lot,taches(r),chunksize=8)))
        print('hasard',np.round(luck,2),round(time.time()-t0),flush=True)
    ref={}
    for n,_ in TF:
        B=B_[n];s0,d0,yr,ny,k0,y0,nd=cadre(B,n);q=bilan(simule(B.o,B.h,B.l,B.c,B.a,np.ones(len(B.c),np.int8),1,0,B.trend,0.,0.,B.cost,np.maximum(B.day-d0,0),nd,s0)[0],yr,ny,k0);ref[n]=dict(sharpe=r_(q[0],3),sh1=r_(q[1],3),sh2=r_(q[2],3),capital=round(1e4*q[3]),maxdd=r_(q[4],3),y0=y0,start=str(pd.Timestamp(B.dates[d0]).date()),end=str(pd.Timestamp(B.dates[-1]).date()),bars=len(B.c)-s0,years=[round(1000*x) for x in q[5]])
    seuil=float(np.percentile(luck,95));fams=[];allv=[]
    for f,F in FAM.items():
        R=res.get(f,[]);R.sort(key=lambda x:-x[5]);rows=[]
        for x in R:
            n,j,di,fl,ei,s,a,b,g,cap,dd,nt,w,pf,ex=x[:15];z=ref[n];rows.append([n,j,di,fl,ei,r_(s,3),r_(a,3),r_(b,3),r_(g,2),round(1e4*cap),round(100*dd),nt,round(100*w),r_(min(pf,99),2),round(100*ex)]+[round(1000*y) for y in x[15:]]);allv.append((f,len(rows)-1,s,a,b,g,cap,n,nt))
        json.dump(dict(id=f,rows=rows),open(f'{S}/{f}.json','w'),separators=(',',':'))
        SS=np.array([x[5] for x in R]);H=np.array([ref[x[0]]['sharpe'] for x in R]);G=np.array([x[8] for x in R]);cp=np.array([x[9] for x in R])
        fams.append(dict(id=f,nom=F['nom'],liens=F['liens'],noms=F['noms'],texte=F['texte'],grille=F['grille'],n=len(R),pos=r_((cp>1).mean(),3),bat=int((SS>H).sum()),med=r_(np.median(SS),2),medb=r_(np.median(G),2),best=rows[0][:15],tf={n:[int(sum(x[0]==n for x in R)),r_(np.median([x[5] for x in R if x[0]==n]),2)] for n,_ in TF if any(x[0]==n for x in R)}))
    V=pd.DataFrame(allv,columns=['f','i','s','a','b','g','cap','tf','nt']);V['h']=V.tf.map(lambda n:ref[n]['sharpe']);V['h1']=V.tf.map(lambda n:ref[n]['sh1']);V['h2']=V.tf.map(lambda n:ref[n]['sh2'])
    ts=[];
    for n,_ in TF:
        q=V[V.tf==n];ts.append(dict(tf=n,n=len(q),pos=r_((q.cap>1).mean(),3),bat=r_((q.s>q.h).mean(),4),med=r_(q.s.median(),2),medb=r_(q.g.median(),2),ordres=round(float(q.nt.median()))))
    # epreuve honnete : on choisit sur la premiere periode, on verifie sur la seconde
    ep=[]
    for k in(10,100,1000):
        q=V.sort_values('a',ascending=False).head(k);ep.append(dict(k=k,avant=r_(q.a.median(),2),apres=r_(q.b.median(),2),bat=r_((q.b>q.h2).mean(),3),perd=r_((q.b<0).mean(),3),or1=r_(q.h1.median(),2),or2=r_(q.h2.median(),2)))
    # une seule variante par famille et unite de temps pour eviter les quasi-doublons
    pick=lambda q:[[r.f,int(r.i)] for r in q.itertuples()]
    top=pick(V.sort_values('s',ascending=False).drop_duplicates(['f','tf']).head(25));app=pick(V.sort_values('a',ascending=False).drop_duplicates(['f','tf']).head(25));V['mn']=np.minimum(V.a-V.h1,V.b-V.h2);reg=pick(V.sort_values('mn',ascending=False).drop_duplicates(['f','tf']).head(25))
    rows=lambda L:[[f]+json.load(open(f'{S}/{f}.json'))['rows'][i] for f,i in L]
    json.dump(dict(calcul=pd.Timestamp.utcnow().strftime('%Y-%m-%dT%H:%MZ'),total=len(V),base=int((V.s>0).sum()),bat=int((V.s>V.h).sum()),batdeux=int((V.mn>0).sum()),positifs=int((V.cap>1).sum()),brutpos=int((V.g>0).sum()),seuil=r_(seuil,2),hasard=r_(np.median(luck),2),dessus=int((V.s>seuil).sum()),split=SPLIT,ref=ref,familles=fams,unites=ts,epreuve=ep,top=rows(top),appris=rows(app),reguliers=rows(reg),dir=[x for _,x in DIR],sorties=EXI),open(S+'/index.json','w'),separators=(',',':'),default=float)
    assert len(V)>50000 and V.s.notna().all();print('OK',len(V),'seuil',seuil,'max',V.s.max(),round(time.time()-t0),flush=True);return V
def main(cache='cache_var'):
    t0=time.time();os.makedirs(cache,exist_ok=True);os.makedirs('out/var',exist_ok=True);m5,D,L,mi=donnees(cache);O=bougies(m5,D,L)
    if mi is None:raise SystemExit('Archives a la minute indisponibles : on garde les resultats precedents')
    O.update(courtes(mi));del mi;p=cache+'/bars.pkl';pd.to_pickle(O,p);print('donnees',{k:(len(v),str(v.index[0])[:10],str(v.index[-1])) for k,v in O.items()},round(time.time()-t0),flush=True)
    grand(O,p,'out/var',t0)
    m=B_['M5'];H1=O['H1'];un=lambda d:d.set_axis((d.index-pd.Timedelta(hours=7)).tz_localize('America/New_York',ambiguous='NaT',nonexistent='NaT').tz_convert('UTC').tz_localize(None)).loc[lambda x:x.index.notna()]
    IL,IC=longs(un(O['M5']),un(H1),None)
    json.dump(IL,open('out/var/intralong.json','w'),separators=(',',':'));json.dump(IC,open('out/var/courbeslong.json','w'),separators=(',',':'))
if __name__=='__main__':main(*sys.argv[1:2])
