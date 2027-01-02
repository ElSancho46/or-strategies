'use strict';
/* Moteur des strategies, identique a variantes.py, execute dans le navigateur.
   Barres : {t (ms UTC), z (ms, horloge New York + 7 h), o,h,l,c,v} ; k = minutes par bougie. */
const Moteur=(()=>{
const N=n=>new Float64Array(n),nanA=n=>N(n).fill(NaN);
const ema=(x,n)=>{const a=2/(n+1),o=N(x.length);o[0]=x[0];for(let i=1;i<x.length;i++)o[i]=o[i-1]+a*(x[i]-o[i-1]);return o};
const rma=(x,n)=>{const o=N(x.length);o[0]=x[0];for(let i=1;i<x.length;i++)o[i]=o[i-1]+(x[i]-o[i-1])/n;return o};
const sma=(x,n)=>{const o=nanA(x.length);let s=0;for(let i=0;i<x.length;i++){s+=x[i];if(i>=n)s-=x[i-n];if(i>=n-1)o[i]=s/n}return o};
const std=(x,n)=>{const o=nanA(x.length);for(let i=n-1;i<x.length;i++){let m=0,q=0;for(let j=i-n+1;j<=i;j++)m+=x[j];m/=n;for(let j=i-n+1;j<=i;j++)q+=(x[j]-m)**2;o[i]=Math.sqrt(q/(n-1))}return o};
const ext=(x,n,g,arg)=>{const L=x.length,o=arg?N(L):nanA(L),d=new Int32Array(L);let a=0,b=0;for(let i=0;i<L;i++){while(b>a&&g*x[d[b-1]]<=g*x[i])b--;d[b++]=i;if(d[a]<=i-n)a++;if(arg)o[i]=i-d[a];else if(i>=n-1)o[i]=x[d[a]]}return o};
const sh=(x,k=1)=>{const o=nanA(x.length);for(let i=k;i<x.length;i++)o[i]=x[i-k];return o};
const map=(n,f)=>{const o=N(n);for(let i=0;i<n;i++)o[i]=f(i);return o},flag=(n,f)=>{const o=new Uint8Array(n);for(let i=0;i<n;i++)o[i]=f(i)?1:0;return o};
const etat=(n,ba,bx,sa,sx)=>{const o=new Int8Array(n);let p=0;for(let i=0;i<n;i++){if(p===1&&bx(i))p=0;if(p===-1&&sx(i))p=0;if(ba(i))p=1;else if(sa(i))p=-1;o[i]=p}return o};
const tenir=(n,b,s,k)=>{const o=new Int8Array(n);let p=0,r=0;for(let i=0;i<n;i++){if(r>0&&--r===0)p=0;if(b(i)){p=1;r=k}else if(s(i)){p=-1;r=k}o[i]=p}return o};
const sg=(a,b)=>{const o=new Int8Array(a.length);for(let i=0;i<o.length;i++){const d=a[i]-b[i];o[i]=d>0?1:d<0?-1:0}return o};
const nz=(x,v=0)=>map(x.length,i=>Number.isNaN(x[i])?v:x[i]);
const J=864e5,H1=36e5,AC=typeof ACTIF==='undefined'?null:ACTIF,FR=AC?AC.frais:[1e-4,5e-4],CR=!!(AC&&AC.crypto);
function barres(B,k){const n=B.length,b={n,k,B};for(const q of['o','h','l','c','v'])b[q]=map(n,i=>B[i][q]);b.z=map(n,i=>B[i].z);
 b.tr=map(n,i=>{const p=i?b.c[i-1]:b.c[0];return Math.max(b.h[i]-b.l[i],Math.abs(b.h[i]-p),Math.abs(b.l[i]-p))});b.a=rma(b.tr,14);b.day=map(n,i=>Math.floor(b.z[i]/J));b.mn=map(n,i=>Math.floor((b.z[i]%J)/6e4));b.t200=sma(b.c,200);b.trend=sg(b.c,b.t200);b.cost=map(n,i=>{const f=b.mn[i]+k;return f>=1425||f<=90?FR[1]:FR[0]});return b}
const ma=(b,t,n)=>t==='EMA'?ema(b.c,n):sma(b.c,n);
const C=['#D4AF37','#5B9BFF','#C58AF9','#8A8F9C'],UP='#4CC38A',DN='#F0716A';
const bandes=(b,n,k,t)=>{const m=t==='b'?sma(b.c,n):ema(b.c,n),s=t==='b'?std(b.c,n):rma(b.tr,n);return[m,map(b.n,i=>m[i]+k*s[i]),map(b.n,i=>m[i]-k*s[i])]};
const lb=(m,u,l)=>[['Moyenne',m,C[0]],['Bande haute',u,C[1]],['Bande basse',l,C[1]]];
const cass=t=>(b,n,k)=>{const[m,u,l]=bandes(b,n,k,t),c=b.c;return{s:etat(b.n,i=>c[i]>u[i],i=>c[i]<m[i],i=>c[i]<l[i],i=>c[i]>m[i]),L:lb(m,u,l)}};
const reb=t=>(b,n,k)=>{const[m,u,l]=bandes(b,n,k,t),c=b.c;return{s:etat(b.n,i=>c[i]<l[i],i=>c[i]>m[i],i=>c[i]>u[i],i=>c[i]<m[i]),L:lb(m,u,l)}};
const dif=b=>map(b.n,i=>i?b.c[i]-b.c[i-1]:0);
const rsi=(b,n)=>{const d=dif(b),u=rma(d.map(x=>Math.max(x,0)),n),v=rma(d.map(x=>Math.max(-x,0)),n);return map(b.n,i=>100*u[i]/Math.max(u[i]+v[i],1e-12))};
const wma=(x,n)=>{const o=nanA(x.length),W=n*(n+1)/2;for(let i=n-1;i<x.length;i++){let s=0;for(let j=0;j<n;j++)s+=x[i-j]*(n-j);o[i]=s/W}return o};
const pyr=x=>{const f=Math.floor(x),d=x-f;return d>.5||(d===.5&&f%2)?f+1:f};
const MOIS=['janv.','févr.','mars','avr.','mai','juin','juil.','août','sept.','oct.','nov.','déc.'];
const OUV={'Tokyo (1 h, heure de Paris)':120,'Londres (9 h)':600,'COMEX (14 h 20)':920,'Bourse de New York (15 h 30)':990};
const orb=(b,t0,rg,dur,mode)=>{const n=b.n,k=b.k,o=new Int8Array(n),A=nanA(n),Z=nanA(n);let cur=-1,hi=0,lo=0,p=0,done=0,m=0;for(let i=0;i<n;i++){if(b.day[i]!==cur){cur=b.day[i];p=0;done=0;m=0;hi=-Infinity;lo=Infinity}const t=b.mn[i]-t0;
 if(t>=0&&t<rg){hi=Math.max(hi,b.h[i]);lo=Math.min(lo,b.l[i]);m++}else if(t>=rg&&t<rg+dur-k&&m>0){if(!done){if(b.c[i]>hi){p=mode;done=1}else if(b.c[i]<lo){p=-mode;done=1}}}else if(t>=rg+dur-k)p=0;if(m&&t<rg+dur){A[i]=hi;Z[i]=lo}o[i]=p}return{s:o,L:[['Haut du range',A,C[1],1],['Bas du range',Z,C[1],1]]}};
const F={
prixma:(b,t,n)=>{const m=ma(b,t,n);return{s:sg(b.c,m),L:[[t+' '+n,m,C[0]]]}},
croisma:(b,t,x,y)=>{const p=ma(b,t,x),q=ma(b,t,y);return{s:sg(p,q),L:[[t+' '+x,p,C[0]],[t+' '+y,q,C[1]]]}},
triplema:(b,t,x,y,w)=>{const p=ma(b,t,x),q=ma(b,t,y),r=ma(b,t,w),u=sg(p,q),v=sg(q,r);return{s:u.map((a,i)=>a===v[i]?a:0),L:[[t+' '+x,p,C[0]],[t+' '+y,q,C[1]],[t+' '+w,r,C[2]]]}},
macd:(b,x,y,s)=>{const p=ema(b.c,x),q=ema(b.c,y),m=map(b.n,i=>p[i]-q[i]),g=ema(m,s);return{s:sg(m,g),P:{n:`MACD ${x}, ${y}, ${s}`,L:[['MACD',m,C[0]],['Signal',g,C[1]]],lev:[0],hist:map(b.n,i=>m[i]-g[i])}}},
donchian:(b,n,m)=>{const c=b.c,a=ext(c,n,1),z=ext(c,m,-1),y=ext(c,n,-1),x=ext(c,m,1);return{s:etat(b.n,i=>c[i]>=a[i],i=>c[i]<=z[i],i=>c[i]<=y[i],i=>c[i]>=x[i]),L:[['Haut du canal',a,C[1]],['Bas du canal',y,C[1]],['Sortie d’achat',z,C[3],1]]}},
bollcass:cass('b'),bollreb:reb('b'),keltcass:cass('k'),keltreb:reb('k'),
squeeze:(b,n,k)=>{const[m,u,l]=bandes(b,n,k,'b'),c=b.c,w=map(b.n,i=>{const x=(u[i]-l[i])/m[i];return Number.isNaN(x)?9:x}),q=ext(w,120,-1),t=ext(map(b.n,i=>w[i]<=q[i]*1.15?1:0),6,1);return{s:etat(b.n,i=>t[i]>0&&c[i]>u[i],i=>c[i]<m[i],i=>t[i]>0&&c[i]<l[i],i=>c[i]>m[i]),L:lb(m,u,l)}},
rsireb:(b,n,lo,x)=>{const r=rsi(b,n),e=x==='à 50'?50:100-lo;return{s:etat(b.n,i=>r[i]<lo,i=>r[i]>e,i=>r[i]>100-lo,i=>r[i]<100-e),P:{n:'RSI '+n,L:[['RSI',r,C[0]]],lev:[lo,50,100-lo]}}},
rsitend:(b,n,t)=>{const r=rsi(b,n);return{s:etat(b.n,i=>r[i]>t,i=>r[i]<50,i=>r[i]<100-t,i=>r[i]>50),P:{n:'RSI '+n,L:[['RSI',r,C[0]]],lev:[100-t,50,t]}}},
stoch:(b,n,s,lo,x)=>{const a=ext(b.h,n,1),z=ext(b.l,n,-1);let k=map(b.n,i=>{const q=100*(b.c[i]-z[i])/Math.max(a[i]-z[i],1e-9);return Number.isNaN(q)?50:q});if(s>1)k=sma(k,s);const e=x==='à 50'?50:100-lo;return{s:etat(b.n,i=>k[i]<lo,i=>k[i]>e,i=>k[i]>100-lo,i=>k[i]<100-e),P:{n:'Stochastique '+n,L:[['Stochastique',k,C[0]]],lev:[lo,50,100-lo]}}},
cci:(b,n,t,s)=>{const p=map(b.n,i=>(b.h[i]+b.l[i]+b.c[i])/3),m=sma(p,n),v=sma(map(b.n,i=>Math.abs(p[i]-(Number.isNaN(m[i])?p[0]:m[i]))),n),z=map(b.n,i=>{const q=(p[i]-m[i])/Math.max(.015*v[i],1e-9);return Number.isNaN(q)?0:q});return{s:s==='rebond'?etat(b.n,i=>z[i]<-t,i=>z[i]>0,i=>z[i]>t,i=>z[i]<0):etat(b.n,i=>z[i]>t,i=>z[i]<0,i=>z[i]<-t,i=>z[i]>0),P:{n:'CCI '+n,L:[['CCI',z,C[0]]],lev:[-t,0,t]}}},
supertrend:(b,n,m)=>{const a=rma(b.tr,n),{h,l,c}=b,o=new Int8Array(b.n),U=nanA(b.n),D=nanA(b.n);let u=(h[0]+l[0])/2+m*a[0],d=(h[0]+l[0])/2-m*a[0],t=1;for(let i=1;i<b.n;i++){const x=(h[i]+l[i])/2;let nu=x+m*a[i],nd=x-m*a[i];if(c[i-1]<=u)nu=Math.min(nu,u);if(c[i-1]>=d)nd=Math.max(nd,d);if(c[i]>u)t=1;else if(c[i]<d)t=-1;u=nu;d=nd;o[i]=t;(t>0?U:D)[i]=t>0?d:u}return{s:o,L:[['Supertrend haussier',U,UP],['Supertrend baissier',D,DN]]}},
sar:(b,f,mx)=>{const{h,l}=b,o=new Int8Array(b.n),U=nanA(b.n),D=nanA(b.n);let up=true,s=l[0],e=h[0],af=f;for(let i=1;i<b.n;i++){s+=af*(e-s);const j=Math.max(0,i-2);if(up){s=Math.min(s,l[i-1],l[j]);if(l[i]<s){up=false;s=e;e=l[i];af=f}else if(h[i]>e){e=h[i];af=Math.min(mx,af+f)}}else{s=Math.max(s,h[i-1],h[j]);if(h[i]>s){up=true;s=e;e=h[i];af=f}else if(l[i]<e){e=l[i];af=Math.min(mx,af+f)}}o[i]=up?1:-1;(up?U:D)[i]=s}return{s:o,L:[['SAR haussier',U,UP,2],['SAR baissier',D,DN,2]]}},
adx:(b,n,t)=>{const R=rma(b.tr,n),u=map(b.n,i=>i?b.h[i]-b.h[i-1]:0),w=map(b.n,i=>i?b.l[i-1]-b.l[i]:0),P=rma(map(b.n,i=>u[i]>w[i]&&u[i]>0?u[i]:0),n),M=rma(map(b.n,i=>w[i]>u[i]&&w[i]>0?w[i]:0),n),p=map(b.n,i=>P[i]/Math.max(R[i],1e-9)),m=map(b.n,i=>M[i]/Math.max(R[i],1e-9)),x=rma(map(b.n,i=>100*Math.abs(p[i]-m[i])/Math.max(p[i]+m[i],1e-9)),n);return{s:etat(b.n,i=>p[i]>m[i]&&x[i]>t,i=>p[i]<m[i],i=>m[i]>p[i]&&x[i]>t,i=>m[i]<p[i]),P:{n:'ADX '+n,L:[['ADX',x,C[0]],['DI haussier',p.map(q=>100*q),UP],['DI baissier',m.map(q=>100*q),DN]],lev:[t]}}},
mom:(b,n)=>{const q=sh(b.c,n);return{s:sg(b.c,q),P:{n:'Momentum '+n+' (%)',L:[['Momentum',map(b.n,i=>100*(b.c[i]/q[i]-1)),C[0]]],lev:[0]}}},
atrcass:(b,k,n,s)=>{const f=s==='suivre'?1:-1,u=i=>i>0&&b.c[i]-b.c[i-1]>k*b.a[i-1],v=i=>i>0&&b.c[i]-b.c[i-1]<-k*b.a[i-1];return{s:f>0?tenir(b.n,u,v,n):tenir(b.n,v,u,n),M:map(b.n,i=>u(i)||v(i)?1:0)}},
ichimoku:(b,x,y,w)=>{const q=n=>{const a=ext(b.h,n,1),z=ext(b.l,n,-1);return map(b.n,i=>(a[i]+z[i])/2)},t=q(x),k=q(y),A=sh(map(b.n,i=>(t[i]+k[i])/2),y),Z=sh(q(w),y),c=b.c,mx=(p,q)=>Number.isNaN(p)||Number.isNaN(q)?NaN:Math.max(p,q),mi=(p,q)=>Number.isNaN(p)||Number.isNaN(q)?NaN:Math.min(p,q);return{s:etat(b.n,i=>c[i]>mx(A[i],Z[i])&&t[i]>k[i],i=>c[i]<k[i],i=>c[i]<mi(A[i],Z[i])&&t[i]<k[i],i=>c[i]>k[i]),L:[['Tenkan',t,C[0]],['Kijun',k,C[1]],['Nuage A',A,UP,1],['Nuage B',Z,DN,1]]}},
aroon:(b,n)=>{const l=ext(b.l,n+1,-1,1),h=ext(b.h,n+1,1,1);return{s:Int8Array.from(l,(x,i)=>Math.sign(x-h[i])),P:{n:'Aroon '+n,L:[['Hausse',map(b.n,i=>100*(n-h[i])/n),UP],['Baisse',map(b.n,i=>100*(n-l[i])/n),DN]],lev:[50]}}},
vortex:(b,n)=>{const p=sma(map(b.n,i=>i?Math.abs(b.h[i]-b.l[i-1]):0),n),m=sma(map(b.n,i=>i?Math.abs(b.l[i]-b.h[i-1]):0),n);return{s:sg(p,m),P:{n:'Vortex '+n,L:[['Hausse',p,UP],['Baisse',m,DN]],lev:[]}}},
trix:(b,n)=>{const e=ema(ema(ema(b.c,n),n),n),q=sh(e);return{s:sg(e,q),L:[['TRIX '+n,e,C[0]]]}},
hull:(b,n)=>{const p=wma(b.c,Math.floor(n/2)),q=wma(b.c,n),x=map(b.n,i=>i<n-1?b.c[0]:2*p[i]-q[i]),h=wma(x,Math.max(2,pyr(Math.sqrt(n))));return{s:sg(h,sh(h,2)),L:[['Hull '+n,map(b.n,i=>i<n+Math.sqrt(n)?NaN:h[i]),C[0]]]}},
kama:(b,n)=>{const c=b.c,a=N(b.n);a[0]=c[0];let v=0;for(let i=1;i<b.n;i++){v+=Math.abs(c[i]-c[i-1]);if(i>n)v-=Math.abs(c[i-n]-c[i-n-1]);const er=i>=n&&v>1e-12?Math.abs(c[i]-c[i-n])/v:0;a[i]=a[i-1]+(er*(2/3-2/31)+2/31)**2*(c[i]-a[i-1])}return{s:sg(c,a),L:[['Kaufman '+n,a,C[0]]]}},
heikin:(b,n)=>{const r=new Int8Array(b.n);let ho=b.o[0],hc=b.c[0],k=0,p=0;for(let i=1;i<b.n;i++){ho=(ho+hc)/2;hc=(b.o[i]+b.h[i]+b.l[i]+b.c[i])/4;const s=hc>ho?1:-1;k=k*s>0?k+s:s;if(Math.abs(k)>=n)p=s;r[i]=p}return{s:r,couleur:r}},
sweep:(b,n,k)=>{const a=sh(ext(b.l,n,-1)),z=sh(ext(b.h,n,1));return{s:tenir(b.n,i=>b.l[i]<a[i]&&b.c[i]>a[i],i=>b.h[i]>z[i]&&b.c[i]<z[i],k),L:[['Liquidité haute',z,C[1],1],['Liquidité basse',a,C[1],1]]}},
fvg:(b,q,n)=>{const{h,l,c,a}=b,B=new Uint8Array(b.n),S=new Uint8Array(b.n),Z=[];let bl=0,bh=0,sl=0,s2=0,bi=-1e9,si=-1e9,zb,zs;for(let i=2;i<b.n;i++){if(l[i]>h[i-2]+q*a[i]){bl=h[i-2];bh=l[i];bi=i;Z.push(zb={i:i-2,j:i+50,a:bl,b:bh,c:1})}else if(i-bi<=50&&l[i]<=bh){if(c[i]>bl)B[i]=1;bi=-1e9;zb.j=i}
 if(h[i]<l[i-2]-q*a[i]){s2=l[i-2];sl=h[i];si=i;Z.push(zs={i:i-2,j:i+50,a:sl,b:s2,c:-1})}else if(i-si<=50&&h[i]>=sl){if(c[i]<s2)S[i]=1;si=-1e9;zs.j=i}}return{s:tenir(b.n,i=>B[i],i=>S[i],n),Z}},
orderblock:(b,q,n)=>{const{o,h,l,c,a}=b,B=new Uint8Array(b.n),S=new Uint8Array(b.n),Z=[];let bi=-1e9,si=-1e9,bl=0,bh=0,sl=0,s2=0,zb,zs;for(let i=7;i<b.n;i++){
 if(c[i]-c[i-3]>q*a[i]){for(let j=i-3;j>i-7;j--)if(c[j]<o[j]){if(!zb||zb.i!==j)Z.push(zb={i:j,j:i+60,a:l[j],b:h[j],c:1});bl=l[j];bh=h[j];bi=i;zb.j=i+60;break}}else if(i-bi<=60&&i-bi>1&&l[i]<=bh){if(c[i]>bl)B[i]=1;bi=-1e9;zb.j=i}
 if(c[i-3]-c[i]>q*a[i]){for(let j=i-3;j>i-7;j--)if(c[j]>o[j]){if(!zs||zs.i!==j)Z.push(zs={i:j,j:i+60,a:l[j],b:h[j],c:-1});sl=l[j];s2=h[j];si=i;zs.j=i+60;break}}else if(i-si<=60&&i-si>1&&h[i]>=sl){if(c[i]<s2)S[i]=1;si=-1e9;zs.j=i}}return{s:tenir(b.n,i=>B[i],i=>S[i],n),Z}},
structure:(b,k)=>{const{h,l,c}=b,r=new Int8Array(b.n),A=nanA(b.n),Z=nanA(b.n);let H=NaN,L=NaN,p=0;for(let i=2*k;i<b.n;i++){const j=i-k;let x=true,y=true;for(let m=j-k;m<=i;m++){if(h[m]>h[j])x=false;if(l[m]<l[j])y=false}if(x)H=h[j];if(y)L=l[j];if(c[i]>H)p=1;else if(c[i]<L)p=-1;r[i]=p;A[i]=H;Z[i]=L}return{s:r,L:[['Dernier sommet',A,C[1],1],['Dernier creux',Z,C[2],1]]}},
support:(b,n,k)=>{const a=sh(ext(b.l,n,-1),3),z=sh(ext(b.h,n,1),3);return{s:tenir(b.n,i=>b.l[i]<=a[i]+.3*b.a[i]&&b.c[i]>a[i]&&b.c[i]>b.o[i],i=>b.h[i]>=z[i]-.3*b.a[i]&&b.c[i]<z[i]&&b.c[i]<b.o[i],k),L:[['Résistance',z,DN,1],['Support',a,UP,1]]}},
repli:(b,n,k)=>{const r=sh(ext(b.h,n,1),10),s=sh(ext(b.l,n,-1),10),u=sh(ext(b.c,9,1)),v=sh(ext(b.c,9,-1));return{s:tenir(b.n,i=>u[i]>r[i]&&b.l[i]<=r[i]+.3*b.a[i]&&b.c[i]>r[i],i=>v[i]<s[i]&&b.h[i]>=s[i]-.3*b.a[i]&&b.c[i]<s[i],k),L:[['Niveau haut',r,C[1],1],['Niveau bas',s,C[2],1]]}},
fibo:(b,n,lv,k)=>{const{h,l,c,a}=b,B=new Uint8Array(b.n),S=new Uint8Array(b.n);let lb_=-1,ls=-1,fib=null;for(let i=n;i<b.n;i++){let ih=i-n,il=i-n;for(let j=i-n;j<=i;j++){if(h[j]>=h[ih])ih=j;if(l[j]<=l[il])il=j}const R=h[ih]-l[il];fib={i:Math.min(ih,il),haut:h[ih],bas:l[il],sens:il<ih?1:-1};if(R<4*a[i])continue;if(il<ih&&i-ih>=2&&ih!==lb_&&l[i]<=h[ih]-lv*R&&c[i]>l[il]){B[i]=1;lb_=ih}if(ih<il&&i-il>=2&&il!==ls&&h[i]>=l[il]+lv*R&&c[i]<h[ih]){S[i]=1;ls=il}}return{s:tenir(b.n,i=>B[i],i=>S[i],k),fib}},
avalement:(b,n)=>{const{o,c}=b,q=i=>c[i]-o[i];return{s:tenir(b.n,i=>i>0&&q(i-1)<0&&q(i)>0&&o[i]<=c[i-1]&&c[i]>o[i-1],i=>i>0&&q(i-1)>0&&q(i)<0&&o[i]>=c[i-1]&&c[i]<o[i-1],n)}},
marteau:(b,k,n)=>{const{o,h,l,c,a}=b,B=i=>Math.abs(c[i]-o[i]),r=i=>h[i]-l[i],lo=i=>Math.min(o[i],c[i])-l[i],hi=i=>h[i]-Math.max(o[i],c[i]);return{s:tenir(b.n,i=>r(i)>.5*a[i]&&lo(i)>k*B(i)&&lo(i)>.6*r(i),i=>r(i)>.5*a[i]&&hi(i)>k*B(i)&&hi(i)>.6*r(i),n)}},
etoile:(b,n)=>{const{o,c,a}=b,q=i=>(c[i]-o[i])/a[i],m=i=>(o[i-2]+c[i-2])/2;return{s:tenir(b.n,i=>i>1&&q(i-2)<-.6&&Math.abs(q(i-1))<.3&&q(i)>.5&&c[i]>m(i),i=>i>1&&q(i-2)>.6&&Math.abs(q(i-1))<.3&&q(i)<-.5&&c[i]<m(i),n)}},
soldats:(b,n,s)=>{const q=i=>(b.c[i]-b.o[i])/b.a[i],u=i=>i>1&&q(i)>.3&&q(i-1)>.3&&q(i-2)>.3,v=i=>i>1&&q(i)<-.3&&q(i-1)<-.3&&q(i-2)<-.3;return{s:s==='suivre'?tenir(b.n,u,v,n):tenir(b.n,v,u,n)}},
doji:(b,m,n)=>{const{o,h,l,c,a}=b,z=i=>i>=m&&Math.abs(c[i]-o[i])<.1*(h[i]-l[i]);return{s:tenir(b.n,i=>z(i)&&c[i]-c[i-m]<-a[i],i=>z(i)&&c[i]-c[i-m]>a[i],n)}},
insidebar:(b,n)=>{const{h,l,c}=b,z=i=>i>1&&h[i-1]<h[i-2]&&l[i-1]>l[i-2];return{s:tenir(b.n,i=>z(i)&&c[i]>h[i-2],i=>z(i)&&c[i]<l[i-2],n)}},
nr:(b,m,n)=>{const r=map(b.n,i=>b.h[i]-b.l[i]),q=ext(r,m,-1),z=i=>i>0&&r[i-1]<=q[i-1];return{s:tenir(b.n,i=>z(i)&&b.c[i]>b.h[i-1],i=>z(i)&&b.c[i]<b.l[i-1],n)}},
suite:(b,m,n,s)=>{const d=sma(dif(b).map(Math.sign),m),u=i=>d[i]>=.999,v=i=>d[i]<=-.999;return{s:s==='contrer'?tenir(b.n,v,u,n):tenir(b.n,u,v,n)}},
ibs:(b,t)=>{const q=map(b.n,i=>b.h[i]===b.l[i]?.5:(b.c[i]-b.l[i])/Math.max(b.h[i]-b.l[i],1e-9));return{s:etat(b.n,i=>q[i]<t,i=>q[i]>.5,i=>q[i]>1-t,i=>q[i]<.5),P:{n:'IBS',L:[['IBS',q,C[0]]],lev:[t,.5,1-t]}}},
divergence:(b,m,n)=>{const r=rsi(b,14),k=Math.floor(m/2),c=b.c,a=ext(c,m,-1),z=ext(c,m,1),A=sh(a,k),Z=sh(z,k),ra=sh(ext(r,m,-1),k),rz=sh(ext(r,m,1),k);return{s:tenir(b.n,i=>c[i]<=a[i]&&r[i]>ra[i]+3&&c[i]<A[i],i=>c[i]>=z[i]&&r[i]<rz[i]-3&&c[i]>Z[i],n),P:{n:'RSI 14',L:[['RSI',r,C[0]]],lev:[30,50,70]}}},
volpic:(b,k,n,s)=>{const m=sma(b.v,50),z=i=>b.v[i]>k*m[i],u=i=>z(i)&&b.c[i]>b.o[i],v=i=>z(i)&&b.c[i]<b.o[i];return{s:s==='suivre'?tenir(b.n,u,v,n):tenir(b.n,v,u,n),P:{n:'Volume',L:[['Seuil',m.map(x=>x*k),C[1]]],hist:b.v,lev:[]}}},
obv:(b,n)=>{const d=dif(b),o=N(b.n);for(let i=1;i<b.n;i++)o[i]=o[i-1]+Math.sign(d[i])*b.v[i];const e=ema(o,n);return{s:sg(o,e),P:{n:'OBV',L:[['OBV',o,C[0]],['Moyenne',e,C[1]]],lev:[]}}},
vwap:(b,k,s)=>{const w=N(b.n),d=N(b.n);let cur=-1,a=0,q=0,g=0,m0=0;for(let i=0;i<b.n;i++){if(b.day[i]!==cur){cur=b.day[i];a=q=g=0;m0=b.c[i]}const p=(b.h[i]+b.l[i]+b.c[i])/3-m0,u=b.v[i]+1;a+=p*u;g+=u;q+=p*p*u;w[i]=m0+a/g;d[i]=Math.sqrt(Math.max(q/g-(a/g)**2,0))}const c=b.c,u=i=>b.mn[i]>=60&&c[i]>w[i]+k*d[i],l=i=>b.mn[i]>=60&&c[i]<w[i]-k*d[i];return{s:s==='rebond'?etat(b.n,l,i=>c[i]>=w[i],u,i=>c[i]<=w[i]):etat(b.n,u,i=>c[i]<w[i],l,i=>c[i]>w[i]),L:[['VWAP',w,C[0]],['Écart haut',map(b.n,i=>w[i]+k*d[i]),C[1],1],['Écart bas',map(b.n,i=>w[i]-k*d[i]),C[1],1]]}},
pivot:(b,q,n)=>{const p=nanA(b.n),r=nanA(b.n),s=nanA(b.n);let cur=null,H=-Infinity,L=Infinity,K=0,P=NaN,ph=NaN,pl=NaN;for(let i=0;i<b.n;i++){if(b.day[i]!==cur){if(cur!==null){P=(H+L+K)/3;ph=H;pl=L}cur=b.day[i];H=-Infinity;L=Infinity}H=Math.max(H,b.h[i]);L=Math.min(L,b.l[i]);K=b.c[i];p[i]=P;r[i]=2*P-pl;s[i]=2*P-ph}
 const c=b.c,o=q==='au-dessus du pivot'?sg(c,p):q[0]==='r'?tenir(b.n,i=>b.l[i]<=s[i]&&c[i]>s[i],i=>b.h[i]>=r[i]&&c[i]<r[i],n):tenir(b.n,i=>i>0&&c[i]>r[i]&&c[i-1]<=r[i],i=>i>0&&c[i]<s[i]&&c[i-1]>=s[i],n);return{s:o,L:[['Pivot',p,C[0],1],['R1',r,DN,1],['S1',s,UP,1]]}},
rond:(b,k,n,s)=>{const c=b.c,dn=i=>Math.floor((i?c[i-1]:1)/k)*k;return{s:s==='rebond'?tenir(b.n,i=>b.l[i]<=dn(i)&&c[i]>dn(i),i=>b.h[i]>=dn(i)+k&&c[i]<dn(i)+k,n):tenir(b.n,i=>c[i]>dn(i)+k,i=>c[i]<dn(i),n),niv:(()=>{const x=Math.floor(c[b.n-1]/k)*k;return[-1,0,1,2].map(j=>['Prix rond',x+j*k])})()}},
orb:(b,m,r,d,s)=>orb(b,OUV[m],r,Math.min(d,1435-OUV[m]-r),s==='cassure'?1:-1),
asie:(b,f,d,s)=>orb(b,0,parseInt(f)*60+60,d,s==='cassure'?1:-1),
heures:(b,x,y)=>{const a=(parseInt(x)+1)%24,z=(parseInt(y)+1)%24;return{s:Int8Array.from(b.mn,m=>{const h=Math.floor((m+b.k)/60)%24;return(a<z?h>=a&&h<z:h>=a||h<z)?1:0})}},
joursem:(b,j,t)=>{const w=['lundi','mardi','mercredi','jeudi','vendredi'].indexOf(j),q={'journée entière':[0,24],'1 h à 9 h':[2,10],'9 h à 14 h':[10,15],'14 h à 18 h':[15,19],'18 h à 23 h':[19,24]}[t];return{s:Int8Array.from(b.z,(z,i)=>{const e=z+b.k*6e4,d=(Math.floor(e/J)+3)%7,h=Math.floor((e%J)/H1);return d===w&&h>=q[0]&&h<q[1]?1:0})}},
mois:(b,x,y)=>{const a=MOIS.indexOf(x)+1,z=MOIS.indexOf(y)+1;return{s:Int8Array.from(b.z,(_,i)=>{let e;if(i<b.n-1)e=b.z[i+1];else{e=b.z[i]+J;while(!CR&&[5,6].includes((Math.floor(e/J)+3)%7))e+=J}const m=new Date(e).getUTCMonth()+1;return(a<=z?m>=a&&m<=z:m>=a||m<=z)?1:0})}}
};
/* regles : [[famille,...reglages],...] ; toutes doivent donner le meme sens */
const calcule=(b,regles)=>{const R=regles.map(([f,...p])=>F[f](b,...p));let s=R[0].s;for(let k=1;k<R.length;k++)s=s.map((x,i)=>x===R[k].s[i]?x:0);return{s,R}};
/* meme simulation que variantes.py ; garde la liste des trades */
function simule(b,s,{dir=0,flt=0,stop=0,tgt=0,sens=1}={},s0=0){const T=[];let p=0,eq=1,te=1,blk=0,st=0,tg=0,cur=null,pk=1,dd=0;const E=N(b.n).fill(1);
 const ferme=(i,px,why)=>{const x=eq/te-1;Object.assign(cur,{j:i,sortie:px,r:x,why});T.push(cur);cur=null};
 const but=i=>{let q=s[i]*sens;if(dir===1&&q<0)q=0;if(dir===-1&&q>0)q=0;if(flt&&q*b.trend[i]<0)q=0;return q};
 for(let i=s0+1;i<=b.n;i++){let q=but(i-1);if(blk){if(q===blk)q=0;else blk=0}
  if(q!==p){if(p){eq*=1-b.cost[i-1];ferme(i-1,b.c[i-1],'règle')}if(q){te=eq;eq*=1-b.cost[i-1];const e=b.c[i-1];st=e-q*stop*b.a[i-1];tg=e+q*tgt*b.a[i-1];cur={i:i-1,sens:q,entree:e,stop:stop?st:null,cible:tgt?tg:null}}p=q}
  if(i===b.n)break;
  if(p){let px=b.c[i],out='';if(stop>0){if(p===1&&b.l[i]<=st){px=Math.min(st,b.o[i]);out='stop'}else if(p===-1&&b.h[i]>=st){px=Math.max(st,b.o[i]);out='stop'}else if(tgt>0&&p===1&&b.h[i]>=tg){px=Math.max(tg,b.o[i]);out='objectif'}else if(tgt>0&&p===-1&&b.l[i]<=tg){px=Math.min(tg,b.o[i]);out='objectif'}}
   eq*=1+p*(px/b.c[i-1]-1);if(eq<1e-6)eq=1e-6;if(out){eq*=1-b.cost[i];ferme(i,px,out);blk=p;p=0}}
  E[i]=eq;pk=Math.max(pk,eq);dd=Math.min(dd,eq/pk-1)}
 return{T,ouvert:cur,eq,dd,E}}
return{barres,F,calcule,simule,MOIS}})();
if(typeof module!=='undefined')module.exports=Moteur;
