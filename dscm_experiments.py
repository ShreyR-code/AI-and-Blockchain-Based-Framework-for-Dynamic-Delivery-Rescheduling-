import numpy as np, pandas as pd, json, time, hashlib, math
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from scipy.stats import norm

SEED=2026
SCEN={'Normal':dict(tr=(.15,.08),rain=None,blk=0.0),'Moderate':dict(tr=(.50,.12),rain=None,blk=0.0),
      'Severe':dict(tr=(1.10,.20),rain=None,blk=0.0),'Rain':dict(tr=(.30,.10),rain=(6,2),blk=0.0),
      'Blockage':dict(tr=(.30,.10),rain=None,blk=1.0),'Combined':dict(tr=(1.10,.20),rain=(6,2),blk=1.0)}
FEATS=['distance_km','hour','temp_c','rain_mm','traffic_idx','road_blocked','stops_left']
THETA=5.0; Q=0.8; ALPHA=0.10; ZA=norm.ppf(1-ALPHA); RHO=0.25; L=30.0

def gen(n,scen,rng):
    s=SCEN[scen]; d=rng.uniform(3,20,n); hour=rng.integers(7,21,n)
    peak=np.isin(hour,[9,10,17,18,19]).astype(float)
    tr=np.clip(rng.normal(*s['tr'],n),0,1.6)
    rain=np.clip(rng.normal(*s['rain'],n),0,12) if s['rain'] else np.clip(rng.exponential(.2,n),0,3)
    blk=(rng.random(n)<s['blk']).astype(float); stops=rng.integers(0,12,n); temp=rng.normal(28,5,n)
    free=d*2.0+stops*1.2; mult=1+.9*tr+.25*peak*tr+.05*np.minimum(rain,8)
    base=d*2.0*mult
    A=base+blk*(.18*d*2.0+4)+stops*1.2+rng.normal(0,1,n)*(.06*base+1.5)
    A=np.maximum(A,.8*free); plan=1.15*free
    df=pd.DataFrame(dict(distance_km=d,hour=hour,temp_c=temp,rain_mm=rain,traffic_idx=tr,road_blocked=blk,stops_left=stops))
    return df,A,free,plan+25,plan-5

rng=np.random.default_rng(SEED)
# training set: weighted mixture of scenarios
tr_parts=[];w={'Normal':.30,'Moderate':.15,'Severe':.15,'Rain':.15,'Blockage':.10,'Combined':.15}
Xtr=[];ytr=[]
for s,wt in w.items():
    df,A,*_=gen(int(60000*wt),s,rng); Xtr.append(df); ytr.append(A)
Xtr=pd.concat(Xtr,ignore_index=True); ytr=np.concatenate(ytr)
# validation for sigma
Xv=[];yv=[]
for s,wt in w.items():
    df,A,*_=gen(int(20000*wt),s,rng); Xv.append(df); yv.append(A)
Xv=pd.concat(Xv,ignore_index=True); yv=np.concatenate(yv)

models={}; train_ms={}
# 1 free-flow estimate
models['Free-flow']=lambda X:X.distance_km.values*2.0+X.stops_left.values*1.2; train_ms['Free-flow']=0.0
# 2 historical average rate by hour
t0=time.perf_counter()
rate=((ytr-1.2*Xtr.stops_left.values)/Xtr.distance_km.values); rate=pd.Series(rate).groupby(Xtr.hour.values).mean()
models['Historical avg']=lambda X:X.distance_km.values*rate.reindex(X.hour.values).values+1.2*X.stops_left.values
train_ms['Historical avg']=(time.perf_counter()-t0)*1e3
# 3 linear regression
t0=time.perf_counter(); lr=LinearRegression().fit(Xtr[FEATS],ytr); train_ms['Linear reg.']=(time.perf_counter()-t0)*1e3
models['Linear reg.']=lambda X:lr.predict(X[FEATS])
# 4 gradient boosting
t0=time.perf_counter(); gb=HistGradientBoostingRegressor(max_iter=300,learning_rate=.08,random_state=0).fit(Xtr[FEATS],ytr); train_ms['Grad. boosting']=(time.perf_counter()-t0)*1e3
models['Grad. boosting']=lambda X:gb.predict(X[FEATS])
sigma={k:float(np.std(yv-f(Xv))) for k,f in models.items()}
SIGF={}
for k,f in models.items():
    pv=f(Xv); ar=np.abs(yv-pv)*np.sqrt(np.pi/2)
    c1,c0=np.polyfit(pv,ar,1); SIGF[k]=(lambda c0,c1:(lambda x:np.maximum(1.0,c0+c1*x)))(c0,c1)

# test sets
NT=10000; test={}
for s in SCEN:
    df,A,free,b,a=gen(NT,s,np.random.default_rng(SEED+list(SCEN).index(s)*17)); test[s]=(df,A,free,b,a)
allX=pd.concat([t[0] for t in test.values()],ignore_index=True)
allA=np.concatenate([t[1] for t in test.values()]); allfree=np.concatenate([t[2] for t in test.values()])
allb=np.concatenate([t[3] for t in test.values()])
pred={k:f(allX) for k,f in models.items()}

R={'sigma':sigma,'train_ms':train_ms}
# ETA accuracy + inference cost
eta={}
for k,f in models.items():
    p=pred[k]; err=allA-p
    t0=time.perf_counter(); f(allX); batch=(time.perf_counter()-t0)/len(allX)*1e6
    one=allX.iloc[[0]]; ts=[]
    for _ in range(200):
        t0=time.perf_counter(); f(one); ts.append((time.perf_counter()-t0)*1e3)
    eta[k]=dict(MAE=float(np.mean(abs(err))),RMSE=float(np.sqrt(np.mean(err**2))),bias=float(err.mean()),us_batch=float(batch),ms_single=float(np.median(ts)))
R['eta']=eta
# delay detection
det={}; y=allA>allb
for k in models:
    yh=(pred[k]-allb)>THETA
    tp=int((y&yh).sum()); fp=int((~y&yh).sum()); fn=int((y&~yh).sum()); tn=int((~y&~yh).sum())
    P=tp/max(tp+fp,1); Rc=tp/max(tp+fn,1)
    det[k]=dict(acc=(tp+tn)/len(y),prec=P,rec=Rc,f1=2*P*Rc/max(P+Rc,1e-9),tp=tp,fp=fp,fn=fn,tn=tn)
R['det']=det; R['pos_rate']=float(y.mean())

# delivery performance
def run(pred_s,q,theta,rng,mk='Grad. boosting'):
    out={}
    for s,(df,A,free,b,a) in test.items():
        p=pred_s(df); trig=(p-b)>theta; e=p+ZA*SIGF[mk](p); acc=rng.random(len(A))<q
        st=A<=b; dyn=(A-RHO*np.maximum(0,A-free))<=b
        pro=np.where(trig&acc,A<=e,A<=b)
        wait_pro=np.where(trig&acc,np.maximum(0,(e-L)-A),np.maximum(0,a-A))
        Ac=A-RHO*np.maximum(0,A-free); pc=p-RHO*np.maximum(0,p-free); tc=(pc-b)>theta; ec=pc+ZA*SIGF[mk](pc)
        comb=np.where(tc&acc,Ac<=ec,Ac<=b)
        out[s]=dict(fdr_comb=1-comb.mean(),fdr_static=1-st.mean(),fdr_dyn=1-dyn.mean(),fdr_pro=1-pro.mean(),
            prop=trig.mean(),acc_n=(trig&acc).sum(),n=len(A),shift=float(np.mean((e-b)[trig&acc])) if (trig&acc).any() else 0.0,
            wait_static=float(np.maximum(0,a-A).mean()),wait_pro=float(wait_pro.mean()),trip=float(A.mean()),
            )
    return out
main=run(models['Grad. boosting'],Q,THETA,np.random.default_rng(1))
R['scen']={s:{k:float(v) for k,v in d.items()} for s,d in main.items()}
mean=lambda key:float(np.mean([main[s][key] for s in main]))
R['overall']={k:mean(k) for k in ['fdr_static','fdr_dyn','fdr_pro','fdr_comb','prop','shift','wait_static','wait_pro','trip']}
R['overall']['car_emp']=float(sum(main[s]['acc_n'] for s in main)/max(sum(main[s]['prop']*main[s]['n'] for s in main),1))
# per ETA-model proposed performance (overall)
perm={}
for k in models:
    o=run(models[k],Q,THETA,np.random.default_rng(1),k); perm[k]=float(np.mean([o[s]['fdr_pro'] for s in o]))
R['fdr_by_model']=perm
# q sweep (pooled over all scenarios) + theory
p=pred['Grad. boosting']; SG=SIGF['Grad. boosting'](p); trig=(p-allb)>THETA; e=p+ZA*SG
PT=float(trig.mean()); p1=float((allA>allb)[trig].mean()); p2=float((allA>e)[trig].mean()); base=float((allA>allb).mean())
qs=[round(x,1) for x in np.arange(0,1.01,.1)]; sim=[];rg=np.random.default_rng(7)
for q in qs:
    acc=rg.random(len(allA))<q; f=np.where(trig&acc,allA>e,allA>allb); sim.append(float(f.mean()))
R['q']=dict(qs=qs,sim=sim,static=base,PT=PT,p1=p1,p2=p2,theory=[base-q*PT*(p1-p2) for q in qs],bound=[base-q*PT*(.5-ALPHA) for q in qs])
# theta sweep
ths=[0,2.5,5,10,15,20,30]; fd=[];pr=[];rg=np.random.default_rng(9)
for th in ths:
    tg=(p-allb)>th; acc=rg.random(len(allA))<Q; fd.append(float(np.where(tg&acc,allA>e,allA>allb).mean())); pr.append(float(tg.mean()))
R['theta']=dict(ths=ths,fdr=fd,prop=pr,static=base)
rs=[];
for r_ in [0,.1,.2,.25,.3,.4,.5]:
    rr=[]
    for sc_,(df,A,free,b,a) in test.items(): rr.append(((A-r_*np.maximum(0,A-free))>b).mean())
    rs.append(float(np.mean(rr)))
R['rho']=dict(selected=RHO,rhos=[0,.1,.2,.25,.3,.4,.5],fdr_dyn=rs)
# overhead
m=float(allA.mean()); accn=float((trig*(rg.random(len(allA))<Q)).mean())
R['chain']=dict(m=m,continuous=m*1000,shipment=3000.0,proposed=accn*1000,slot_bytes=96,accepted_rate=accn)
# computational cost (python reference implementations)
def slots(eta_,ws=840.0):
    out=[]
    for k in range(5):
        s=math.ceil(eta_/5)*5+15*k; e_=s+30; d=s-ws; fp=100/(1+math.exp((e_-eta_)/6))
        out.append((1*d+.3*20+.5*.3*d+.4*fp,s,e_))
    return sorted(out)
def tm(fn,n=3000):
    t0=time.perf_counter()
    for _ in range(n): fn()
    return (time.perf_counter()-t0)/n*1e3
chain=[];prev='0'*64
def add():
    global prev
    blk=dict(idx=len(chain),delivery='ab12',orig='14:00-14:30',rev='14:45-15:15',ts=1.0,prev=prev)
    blk['hash']=hashlib.sha256(json.dumps(blk,sort_keys=True).encode()).hexdigest(); prev=blk['hash']; chain.append(blk)
def verify():
    pv='0'*64
    for b in chain:
        body={k:v for k,v in b.items() if k!='hash'}
        if b['prev']!=pv or hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()!=b['hash']: return False
        pv=b['hash']
    return True
R['cost']=dict(eta_gb_ms=eta['Grad. boosting']['ms_single'],slots_ms=tm(lambda:slots(865.0)),append_ms=tm(add,1000))
R['cost']['verify1000_ms']=tm(verify,20)
json.dump(R,open('out/results.json','w'),indent=1)
print(json.dumps({k:R[k] for k in ['sigma','train_ms','eta','det','pos_rate','scen','overall','fdr_by_model','q','theta','rho','chain','cost']},indent=1,default=float))
for s in R['scen']: print(s,{k:round(v,3) for k,v in R['scen'][s].items() if k in('fdr_static','fdr_dyn','fdr_pro','fdr_comb','prop','shift','wait_pro','trip')})
