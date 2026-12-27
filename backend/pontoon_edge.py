"""
House edge of Asian Pontoon, from the rules in PONTOON.md. Run: python pontoon_edge.py

A model for checking the RULES against published figures, before the game is
built; the table does not use it. Composition-dependent play, cards drawn
without replacement; split hands are treated as independent of each other.
"""
import time
from multiprocessing import Pool
import solver
from solver import Rules,_Upcard,_total
class U(_Upcard):
    def __init__(s,o,up):
        super().__init__(Rules(decks=o['decks'],h17=o['h17'],tens_per_deck=12),up); s.barred=0; s.o=o; s.memo={}
        n=4*o['decks']; k=o['decks']
        su=4*k*(k-1)*(k-2)/(n*(n-1)*(n-2)); s.b777=1.5*(1-su)+2*su*.75+3*su*.25; s.su=su
    def pay21(s,c,first):
        n=len(c)
        if n==2: return 1.5 if first else 1.0
        if not s.o['bonus'] or not (first or s.o['split_bonus']): return 1.0
        if n==5: return 1.5
        if n==6: return 2.0
        if n>=7: return 3.0
        if c==(6,7,8): return 1.5*15/16+2*3/64+3/64
        if c==(7,7,7): return s.b777+(s.su*s.o['super'] if first and s.up==7 else 0)
        return 1.0
    # every value is (a, q): a = result apart from live bets lost to a dealer blackjack; q = P(live AND blackjack)
    def st(s,t,rem,stake=1.0):
        d=s.dealer(rem); w=d[22]+sum(p for k,p in d.items() if 0<k<t); l=sum(p for k,p in d.items() if t<k<22)
        return (stake*(w-l), d[0])
    def dbl(s,c,gone,sh):
        hard=sum(c); a=q=0
        for r,p in s.draws(c+gone):
            t=hard+r+(10 if r==1 and hard+11<=21 else 0); c2=tuple(sorted(c+(r,)))
            if t>21: x=(-2.0,0)
            elif t==21: x=(2.0,0)
            else:
                x=s.st(t,c2+gone,2.0)
                if s.o['ddr'] and (s.up in(1,10) or s.o.get('any')) and (not gone or s.o.get('any')):
                    pb=s.dealer(c2+gone)[0]; y=(-(1-pb),pb)
                    if y[0]-y[1]>x[0]-x[1]: x=y
            a+=p*x[0]; q+=p*x[1]
        return a,q
    def v(s,c,gone=(),sh=1.0,first=True):
        key=(c,gone,sh,first); r=s.memo.get(key)
        if r: return r
        t,soft=_total(c)
        if t>21: r=(-1.0,0.0)
        elif t==21: r=(s.pay21(c,first),0.0)
        else:
            opts=[s.st(t,c+gone)]
            if soft or t<19:
                a=q=0
                for k,p in s.draws(c+gone):
                    x=s.v(tuple(sorted(c+(k,))),gone,sh,first); a+=p*x[0]; q+=p*x[1]
                opts.append((a,q))
            if len(c)==2 or s.o['nlc']: opts.append(s.dbl(c,gone,sh))
            if len(c)==2 and first and s.up in(1,10) and s.o['surr']:
                pb=s.dealer(c+gone)[0]; opts.append((-.5*(1-pb),pb))
            r=max(opts,key=lambda x:x[0]-sh*x[1])
        s.memo[key]=r; return r
    def split(s,r):
        gone=(r,); pb=s.dealer((r,r))[0]; dr=s.draws((r,r)); ace=r==1; a0=0;pi0=0;pp=0
        for k,p in dr:
            c=tuple(sorted((r,k)))
            if ace: t=_total(c)[0]; x=(1.0,0) if t==21 else s.st(t,c+gone)
            else: x=s.v(c,gone,.5 if s.o['obbo'] else 1.0,False)
            y=(x[0]-(0 if s.o['obbo'] else x[1]),1-x[1]/pb if pb and s.o['obbo'] else 1)
            if k==r: pp=p;pa=y
            else: a0+=p*y[0]; pi0+=p*y[1]
        # returns (sum of a, prob no live bet)   ; without OBBO, count live bets instead
        def run(n,room):
            if n==0: return (0.0,1.0)
            A=run(n-1,room); q=1-pp
            keep=(pa[0]+A[0],pa[1]*A[1])
            if room>0 and not (ace and s.o.get('ace1')):
                ag=run(n+1,room-1)
                if ag[0]+pb*ag[1]>keep[0]+pb*keep[1]: keep=ag
            return (a0+q*A[0]+pp*keep[0], pi0*A[1]+pp*keep[1])
        A,none=run(2,s.o['splits']-1)
        if not s.o['obbo']: return A
        return A-pb*(1-none)
def one(args):
    o,up=args; u=U(o,up); full=[0]+[4*o['decks']]*9+[12*o['decks']]; n=sum(full); ev=0; play={}
    for a in range(1,11):
        for b in range(a,11):
            left=u.shoe[:]; w=left[a]; left[a]-=1; w*=left[b]*(1 if a==b else 2)
            x=u.v((a,b)); e=x[0]-x[1]
            if a==b: e=max(e,u.split(a))
            ev+=full[up]/n*w/((n-1)*(n-2))*e
    return ev
B=dict(decks=8,h17=True,obbo=True,splits=2,nlc=False,bonus=True,split_bonus=True,super=100,surr=True,ddr=False)
G=dict(ddr=True)
R=dict(ddr=True,any=True,splits=3,ace1=True,obbo=False)
GENTING=dict(ddr=True)
SENTOSA=dict(ddr=True,any=True,splits=3,ace1=True,obbo=False)
V=[('Genting (published: 0.49%)',GENTING),('Genting, doubling on any number of cards (published: 0.34%)',{**GENTING,'nlc':True}),
('Genting, no rescue after doubling',{}),('Genting, no bonus payouts',{**GENTING,'bonus':False}),
('Genting, no surrender',{**GENTING,'surr':False}),('Resorts World Sentosa sheet, 8 decks',SENTOSA)]
if __name__=='__main__':
    t=time.time(); jobs=[({**B,**d},u) for _,d in V for u in range(1,11)]
    with Pool(8) as p: r=p.map(one,jobs,chunksize=1)
    for i,(n,_) in enumerate(V): print(f'{-100*sum(r[i*10:i*10+10]):.3f}%  {n}',flush=True)
    print(round(time.time()-t),'s')
