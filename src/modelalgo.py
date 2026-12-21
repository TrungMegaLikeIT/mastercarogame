from pathlib import Path
import uuid
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from numba import njit

N=15; A=N*N
DEVICE=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
HYBRID_STAGES=(8,24,48)
REUSE_TREE=True
DEFENSIVE_VCF_NODES=40
VCF_DEPTH,VCF_NODES=3,180
DIRS=np.array([[0,1],[1,0],[1,1],[1,-1]],np.int32)
WINDOWS=np.array([[(r+k*dr)*N+c+k*dc for k in range(5)] for r in range(N) for c in range(N) for dr,dc in DIRS if 0<=r+4*dr<N and 0<=c+4*dc<N],np.int32)

@njit
def inside(r,c): return 0 <= r < N and 0 <= c < N


@njit
def win(b,a,p):
    r,c = a//N,a%N
    for dr,dc in DIRS:
        count = 1
        for sign in (-1,1):
            x,y = r+sign*dr,c+sign*dc
            while inside(x,y) and b[x*N+y] == p:
                count += 1; x += sign*dr; y += sign*dc
        if count >= 5: return True
    return False


@njit
def threats(b,p):
    out = np.zeros(A,np.bool_)
    for w in WINDOWS:
        count,empty = 0,-1
        for a in w:
            if b[a] == p: count += 1
            elif b[a] == 0: empty = a
            else: break
        if count == 4 and empty >= 0:
            out[empty] = True
    return out


@njit
def forks(b,p):
    first = np.full(A,-1,np.int32)
    out = np.zeros(A,np.bool_)
    for w in WINDOWS:
        count, e1,e2 = 0,-1,-1
        for a in w:
            if b[a] == p: count += 1
            elif b[a] == 0:
                e2=e1; e1=a
        if count == 3 and e2 >= 0:
            if first[e1] != -1 and first[e1] != e2: out[e1]=True
            if first[e2] != -1 and first[e2] != e1: out[e2]=True
            first[e1]=e2; first[e2]=e1
    return out


@njit
def nearby(b,a):
    r,c = a//N,a%N
    for dr in range(-2,3):
        for dc in range(-2,3):
            if inside(r+dr,c+dc) and b[(r+dr)*N+c+dc] != 0: return True
    return False


@njit
def candidates(b):
    out=np.zeros(A,np.bool_)
    for a in range(A):
        if b[a] == 0 and nearby(b,a): out[a]=True
    if not out.any() and b[A//2] == 0: out[A//2]=True
    return out


@njit
def point(b,a,p):
    r,c=a//N,a%N; total=0
    for dr,dc in DIRS:
        length=1; ends=0
        for sign in (-1,1):
            x,y=r+sign*dr,c+sign*dc
            while inside(x,y) and b[x*N+y]==p:
                length+=1; x+=sign*dr; y+=sign*dc
            if inside(x,y) and b[x*N+y]==0: ends+=1
        if length>=5: return 1000000
        score=0
        if ends==2:
            if length==4: score=50000
            elif length==3: score=3000
            elif length==2: score=160
            else: score=4
        elif ends==1:
            if length==4: score=7000
            elif length==3: score=300
            elif length==2: score=25
        for start in range(-4,1):
            own=0; valid=True
            for k in range(5):
                t=start+k; x,y=r+t*dr,c+t*dc
                if not inside(x,y) or b[x*N+y]==-p:
                    valid=False; break
                if t==0 or b[x*N+y]==p: own+=1
            if valid:
                if own==5: return 1000000
                if own==4: score=max(score,6500)
                elif own==3: score=max(score,450)
                elif own==2: score=max(score,40)
        total+=score
    return total


@njit
def rank(b,p,width=10):
    w=threats(b,p)
    if w.any(): return np.flatnonzero(w)[:width]
    w=threats(b,-p)
    if w.any(): return np.flatnonzero(w)[:width]
    ids=np.flatnonzero(candidates(b)); scores=np.empty(len(ids),np.int64)
    for i,a in enumerate(ids):
        scores[i]=100*point(b,a,p)+105*point(b,a,-p)-abs(a//N-N//2)-abs(a%N-N//2)
    return ids[np.argsort(scores)[::-1][:width]]


@njit
def tactical(b,p,root=False):
    own=threats(b,p); opp=threats(b,-p)
    if own.any(): return own,1
    if opp.sum()>=2: return opp,-1
    if opp.any(): return opp,2
    f=forks(b,p)
    if f.any(): return f,1
    mask=candidates(b)
    if root and forks(b,-p).any():
        safe=mask.copy()
        for a in np.flatnonzero(mask):
            b[a]=p
            if not threats(b,p).any() and forks(b,-p).any(): safe[a]=False
            b[a]=0
        if safe.any(): mask=safe
    return mask,2


class Game:
    def __init__(self): self.b=np.zeros(A,np.int8); self.p=1; self.last=-1; self.result=None; self.moves=[]; self._trees={}; self.search_meta={}
    def clone(self):
        g=Game(); g.b=self.b.copy(); g.p=self.p; g.last=self.last; g.result=self.result; g.moves=self.moves.copy(); return g
    def step(self,a):
        a=int(a); assert self.result is None and 0<=a<A and self.b[a]==0
        self._trees={k:node.children[a] for k,node in self._trees.items() if a in node.children}
        self.b[a]=self.p; self.last=a; self.moves.append(a)
        if win(self.b,a,self.p): self.result=self.p
        elif not (self.b==0).any(): self.result=0
        self.p=-self.p
    def state(self): return encode(self.b,self.p,self.last)


def encode(b,p,last):
    x=np.zeros((3,A),np.int8); x[0]=b==p; x[1]=b==-p; x[2]=b==0
    return x.reshape(3,N,N)


class ResidualBlock(nn.Module):
    def __init__(self,c):
        super().__init__()
        self.conv1=nn.Conv2d(c,c,3,padding=1); self.bn1=nn.BatchNorm2d(c)
        self.conv2=nn.Conv2d(c,c,3,padding=1); self.bn2=nn.BatchNorm2d(c)
    def forward(self,x):
        return F.relu(x+self.bn2(self.conv2(F.relu(self.bn1(self.conv1(x))))))


class GomokuNet(nn.Module):
    def __init__(self,blocks=5):
        super().__init__(); c=32
        self.conv_init=nn.Conv2d(3,c,3,padding=1); self.bn_init=nn.BatchNorm2d(c)
        self.res_blocks=nn.ModuleList([ResidualBlock(c) for _ in range(blocks)])
        self.policy_conv1=nn.Conv2d(c,c//2,3,padding=1); self.policy_bn1=nn.BatchNorm2d(c//2)
        self.policy_conv2=nn.Conv2d(c//2,1,3,padding=1)
        self.value_conv=nn.Conv2d(c,1,1); self.value_bn=nn.BatchNorm2d(1)
        self.value_fc1=nn.Linear(A,128); self.value_fc2=nn.Linear(128,1)
    def forward(self,x):
        h=F.relu(self.bn_init(self.conv_init(x)))
        for block in self.res_blocks: h=block(h)
        logits=self.policy_conv2(F.relu(self.policy_bn1(self.policy_conv1(h)))).flatten(1)
        v=F.relu(self.value_bn(self.value_conv(h))).flatten(1)
        v=torch.tanh(self.value_fc2(F.relu(self.value_fc1(v)))).squeeze(1)
        return logits,v  # adapter: upstream returns value, logits instead


def masked(logits,x): return logits.float().masked_fill((x[:,0]+x[:,1]).reshape(-1,A)>0,-1e9)


@torch.inference_mode()
def infer(net,states):
    ps,vs=[],[]
    if net is not None: net.eval()
    for i in range(0,len(states),128):
        x=torch.as_tensor(np.asarray(states[i:i+128]),device=DEVICE,dtype=torch.float32)
        if net is None:  # uniform-prior, zero-value search control
            l=torch.zeros((len(x),A),device=DEVICE); v=torch.zeros(len(x),device=DEVICE)
        else: l,v=net(x)
        ps.extend(masked(l,x).softmax(1).cpu().numpy()); vs.extend(v.cpu().numpy())
    return np.asarray(ps),np.asarray(vs)


class Node:
    def __init__(self):
        self.prior=None; self.n=np.zeros(A,np.int32); self.w=np.zeros(A,np.float32); self.children={}


def prior(b,p,policy,mask):
    ids=np.flatnonzero(mask); top=ids[np.argsort(policy[ids])[-20:]]
    heur=rank(b,p,8); heur=heur[mask[heur]]
    selected=np.unique(np.concatenate([top,heur])); out=np.zeros(A,np.float32)
    out[selected]=np.maximum(policy[selected],1e-8); out/=out.sum()
    if len(heur): out*=.85; out[heur]+=.15/len(heur)
    return out


def backup(path,v):
    for node,a in reversed(path):
        v=-v; node.n[a]+=1; node.w[a]+=v


@njit
def four_creators(b,p):
    out=np.zeros(A,np.bool_)
    for w in WINDOWS:
        own=0; e1=-1; e2=-1
        for a in w:
            if b[a]==p: own+=1
            elif b[a]==0: e2=e1; e1=a
        if own==3 and e2>=0: out[e1]=True; out[e2]=True
    return out


@njit
def vcf_inner(b,p,depth,budget):
    if depth<=0 or budget[0]<=0: return -1
    budget[0]-=1
    own=threats(b,p); opp=threats(b,-p)
    if own.any(): return np.flatnonzero(own)[0]
    if opp.sum()>=2: return -1
    moves=four_creators(b,p)
    if opp.any(): moves=moves & opp
    for a in np.flatnonzero(moves):
        b[a]=p; t=threats(b,p); enemy=threats(b,-p); success=False
        if not enemy.any():
            if t.sum()>=2: success=True
            elif t.sum()==1 and depth>1:
                d=np.flatnonzero(t)[0]; b[d]=-p
                if not win(b,d,-p): success=vcf_inner(b,p,depth-1,budget)>=0
                b[d]=0
        b[a]=0
        if success: return a
        if budget[0]<=0: break
    return -1  # unknown, NOT proof of loss


@njit
def vcf_move(b,p,depth,nodes):
    return vcf_inner(b,p,depth,np.array([nodes],np.int32))


@njit
def defense_proof(b,a,p):
    b[a]=p; lost=False
    if not win(b,a,p): lost=vcf_move(b,-p,2,DEFENSIVE_VCF_NODES)>=0
    b[a]=0
    return lost


def hybrid(net,games):
    ps,vs=infer(net,[g.state() for g in games]); result=[-1]*len(games)
    roots={}; rows={}; masks={}; budgets={}; prev={}; leaves=[]; meta=[]
    for i,(g,p) in enumerate(zip(games,ps)):
        mask,z=tactical(g.b,g.p,True)
        g.search_meta=dict(simulations=0,reused_visits=0,reason='tactical',value=float(vs[i]))
        if z!=2 or mask.sum()==1:
            result[i]=int(np.argmax(np.where(mask,p,-1))); continue
        proof=vcf_move(g.b,g.p,VCF_DEPTH,VCF_NODES)
        if proof>=0:
            result[i]=int(proof); g.search_meta['reason']='VCF'; continue
        ids=np.flatnonzero(mask); top=ids[np.argsort(p[ids])[-10:]]; h=rank(g.b,g.p,4)
        ids=np.unique(np.r_[top,h[mask[h]]]); row=np.full(len(ids),np.nan,np.float32)
        rows[i]=(ids,row); masks[i]=mask.copy()
        enemy_has_four=bool(four_creators(g.b,-g.p).any())
        for j,a in enumerate(ids):
            nxt=g.clone(); nxt.step(a)
            if nxt.result is not None: row[j]=nxt.result*g.p
            else:
                _,z=tactical(nxt.b,nxt.p,False)
                if z!=2: row[j]=-z
                elif enemy_has_four and defense_proof(g.b,int(a),g.p): row[j]=-1.
                else: leaves.append(nxt.state()); meta.append((row,j))
    if leaves:
        _,values=infer(net,leaves)
        for (row,j),v in zip(meta,values): row[j]=float(np.clip(-v,-.98,.98))
    for i,(ids,row) in rows.items():
        g=games[i]; p=ps[i]; score=row+.08*np.log(np.maximum(p[ids],1e-8)); safe=row>-.999
        if safe.any(): score[~safe]=-1e6
        order=np.argsort(score)[::-1]; a=int(ids[order[0]]); margin=float(score[order[0]]-score[order[1]]) if len(order)>1 else 1.
        raw=int(np.argmax(np.where(masks[i],p,-1)))
        g.search_meta.update(lookahead_move=a,policy_move=raw,lookahead_margin=margin)
        if a==raw and margin>.20 and p[a]>.50 and row[order[0]]>-.65:
            result[i]=a; g.search_meta['reason']='policy/value agreement'; continue
        k=('hybrid',id(net)); node=g._trees.get(k) if REUSE_TREE else None
        if node is None: node=Node()
        allowed=masks[i].copy()
        if safe.any(): allowed[ids[~safe]]=False
        node.prior=prior(g.b,g.p,p,allowed)
        node.n[node.prior<=0]=0; node.w[node.prior<=0]=0
        if REUSE_TREE: g._trees[k]=node
        roots[i]=node; budgets[i]=0; prev[i]=None
        g.search_meta.update(reason='progressive MCTS',reused_visits=int(node.n.sum()))
    active=set(roots)
    for iteration in range(HYBRID_STAGES[-1]):
        if not active: break
        batch=[]; xx=[]
        for i in sorted(active):
            g=games[i]; node=roots[i]; b=g.b.copy(); p=g.p; path=[]; budgets[i]+=1
            while True:
                q=node.w/np.maximum(node.n,1); u=1.6*node.prior*np.sqrt(1+node.n.sum())/(1+node.n)
                a=int(np.argmax(np.where(node.prior>0,q+u,-np.inf)))
                b[a]=p; path.append((node,a))
                if win(b,a,p): backup(path,-1.); break
                if not (b==0).any(): backup(path,0.); break
                p=-p
                if a not in node.children: node.children[a]=Node()
                node=node.children[a]
                if node.prior is None:
                    mask,z=tactical(b,p,False)
                    if z!=2: backup(path,float(z)); break
                    batch.append((node,path,b.copy(),p,mask)); xx.append(encode(b,p,a)); break
        if xx:
            pp,vv=infer(net,xx)
            for (node,path,b,p,mask),pol,v in zip(batch,pp,vv):
                node.prior=prior(b,p,pol,mask); backup(path,float(v))
        if iteration+1 not in HYBRID_STAGES: continue
        for i in list(active):
            root=roots[i]; a=int(root.n.argmax()); ids=np.argsort(root.n)[::-1]; runner=int(ids[1]); q=root.w/np.maximum(root.n,1)
            share=float(root.n[a]/max(root.n.sum(),1)); gap=float(q[a]-q[runner]); stable=prev[i]==a; prev[i]=a
            agree=a==games[i].search_meta['lookahead_move']
            confident=(root.n[runner]>=2 and share>=.55 and gap>.22 and (stable or agree))
            if confident or iteration+1==HYBRID_STAGES[-1]:
                result[i]=a; active.remove(i)
                games[i].search_meta.update(simulations=budgets[i],visit_share=share,q_gap=gap,reason='early stop' if confident and iteration+1<HYBRID_STAGES[-1] else 'max budget')
    assert all(a>=0 and g.b[a]==0 for g,a in zip(games,result))
    return result


def _load_demo_model():
    path=Path('/content/caro_model.pth')
    if not path.is_file():
        raise FileNotFoundError('Upload lastest_model.pth to /content first.')
    if path.stat().st_size > 16*1024**2:
        raise ValueError('Unexpected checkpoint size.')
    ck=torch.load(path,map_location='cpu',weights_only=True)
    if not isinstance(ck,dict) or ck.get('format_version')!=91 or ck.get('blocks')!=5:
        raise ValueError('Expected a V9.1 checkpoint.')
    model=GomokuNet(5)
    sd=ck.get('model_state_dict')
    expected=model.state_dict()
    if not isinstance(sd,dict) or set(sd)!=set(expected):
        raise ValueError('Invalid checkpoint tensors.')
    for k,t in sd.items():
        if not isinstance(t,torch.Tensor) or t.shape!=expected[k].shape or t.dtype!=expected[k].dtype or t.layout!=torch.strided:
            raise ValueError('Invalid checkpoint tensor.')
        if t.is_floating_point() and not torch.isfinite(t).all().item():
            raise ValueError('Invalid checkpoint values.')
    model.load_state_dict(sd,strict=True)
    return model.to(DEVICE).eval().requires_grad_(False)

class _DemoArena:
    def __init__(self,model):
        self.model=model; self.g=Game(); self.human=1
    def state(self,error=None):
        g=self.g
        return dict(moves=[int(a) for a in g.moves],human=self.human,turn=int(g.p),
                    result=None if g.result is None else int(g.result),error=error)
    def ai(self):
        if self.g.result is None and self.g.p!=self.human:
            with torch.inference_mode():
                a=int(hybrid(self.model,[self.g])[0])
            self.g.step(a)
    def action(self,action,value=None):
        try:
            if action=='state': return self.state()
            if action=='reset' and type(value) is int and value in (-1,1):
                self.g=Game(); self.human=value; self.ai()
            elif action=='move' and type(value) is int and 0<=value<A:
                if self.g.result is None and self.g.p==self.human and self.g.b[value]==0:
                    self.g.step(value); self.ai()
            else: return self.state('Invalid action.')
            return self.state()
        except Exception:
            return self.state('Game error. Start a new game.')

