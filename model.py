"""V2 project model. Only the Python standard library is required."""
import copy, itertools, math
import legacy
import time_tools as tt
from legacy import uid, key, elements, stage, interfaces

LEVELS=['L0 无专业知识','L1 科普性知识','L2 基础专业知识','L3 交互型专业知识','L4 联合研究能力','L5 独立原创研究能力']

def migrate(raw):
    p=copy.deepcopy(raw)
    if p.get('version') not in (1,2): raise ValueError('不支持的项目版本')
    p['version']=2
    p.setdefault('knowledge',[]); p.setdefault('H',{})
    for e in p['experts']:
        e.setdefault('profile',''); e.setdefault('evidence','')
    for s in p['stages']:
        for f in ['Q','B','roles','selected']: s.setdefault(f,{})
        s.setdefault('min_hours',1.0)
        tt.migrate_stage(s)
    return validate(p)

def validate(p):
    if p.get('version')!=2: raise ValueError('需要V2项目')
    # Preserve V1 core semantics without copying the potentially large matrices.
    legacy.validate(dict(p,version=1))
    import re
    ks=set(); es={e['id'] for e in p['experts']}; ns={e[2]:e[0] for e in elements(p)}
    for k in p['knowledge']:
        kid=k['id']
        if kid in ks or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',kid): raise ValueError('知识领域ID无效')
        ks.add(kid)
    def scores(mapping, check, allowed):
        for k,v in mapping.items():
            if not check(k.split('|')) or type(v) is not int or v not in allowed: raise ValueError('能力矩阵存在无效引用或等级: '+k)
    def edge(a): return len(a)>=2 and a[0] in ns and a[1] in ns and ns[a[0]]!=ns[a[1]]
    scores(p['H'],lambda a:len(a)==2 and a[0] in es and a[1] in ks,range(6))
    for s in p['stages']:
        scores(s['Q'],lambda a:len(a)==3 and edge(a) and a[2] in ks,range(6))
        scores(s['B'],lambda a:len(a)==3 and edge(a) and a[2] in es,range(3))
        tt.validate_stage(s,ns)
        h=s['min_hours']
        if not isinstance(h,(float,int)) or not math.isfinite(h) or h<=0: raise ValueError('最少参与工时必须大于0')
        for ik, group in s['selected'].items():
            if not edge(ik.split('|')) or not isinstance(group,list) or len(set(group))!=len(group) or any(x not in es for x in group): raise ValueError('接口人员引用无效')
        for rk,role in s['roles'].items():
            a=rk.split('|')
            if len(a)!=3 or not edge(a) or a[2] not in es or role not in ('转译牵头','联合转译','专业支持'): raise ValueError('角色引用无效')
    return p

def requirements(p,s,ik):
    return {k['id']:s['Q'].get(key(ik,k['id']),0) for k in p['knowledge'] if s['Q'].get(key(ik,k['id']),0)>0}

def score(p,s,ik,eid):
    q=requirements(p,s,ik)
    if not q: return None
    return sum(min(v,p['H'].get(key(eid,k),0)) for k,v in q.items())/sum(q.values())

def gaps(p,s,ik,group):
    q=requirements(p,s,ik)
    return {k:max(0,v-max((p['H'].get(key(e,k),0) for e in group),default=0)) for k,v in q.items()}

def bridge_ok(s,ik,group):
    b=[s['B'].get(key(ik,e),0) for e in group]
    return 2 in b or b.count(1)>=2

def talent(p,eid):
    vals=[p['H'].get(key(eid,k['id'])) for k in p['knowledge']]
    if not vals or not any(v is not None for v in vals): return '未评估'
    deep=sum(v is not None and v>=4 for v in vals); interact=sum(v is not None and v>=3 for v in vals)
    if deep>=3: return '梳型候选'
    if deep>=2: return 'π型候选'
    if deep==1 and interact>=2: return 'T型候选'
    if deep==1: return 'I型候选'
    if interact>=2: return 'T型雏形候选'
    return '培养中/待评估'

def search(p,s,ik,remaining=None,limit=200000):
    """Min cardinality for ONE interface under current residual capacity.
    Require per-knowledge coverage, confirmed bridge and hours. No summed L scores.
    B=2 verified lead, B=1 approved co-translator; two B=1 can jointly bridge.
    Limit search; incomplete search never reports proven infeasibility."""
    q=requirements(p,s,ik); need=float(s['needs'].get(ik,16)); mh=float(s['min_hours'])
    if not q: return dict(status='未设置Q',group=[],tested=0)
    if need<=0: return dict(status='工时需求为0',group=[],tested=0)
    cap=remaining if remaining is not None else {e['id']:float(e['capacity']) for e in p['experts']}
    ids=[e['id'] for e in p['experts'] if cap.get(e['id'],0)+1e-8>=mh]
    if any(gaps(p,s,ik,ids).values()): return dict(status='知识覆盖不足',group=[],tested=0)
    if not bridge_ok(s,ik,ids): return dict(status='缺少已确认转译人员',group=[],tested=0)
    if sum(cap[e] for e in ids)+1e-8<need: return dict(status='可用工时不足',group=[],tested=0)
    tested=0
    for n in range(1,min(len(ids),int((need+1e-8)/mh))+1):
        best=None; quality=None
        for group in itertools.combinations(ids,n):
            if tested>=limit:
                return dict(status='搜索上限：已有同人数最小可行方案' if best else '搜索上限：尚未找到方案',group=list(best or []),tested=tested)
            tested+=1
            if sum(cap[e] for e in group)+1e-8<need or not bridge_ok(s,ik,group) or any(gaps(p,s,ik,group).values()): continue
            rank=(sum(s['B'].get(key(ik,e),0)==2 for e in group),sum(score(p,s,ik,e) or 0 for e in group),sum(cap[e] for e in group))
            if best is None or rank>quality: best=group; quality=rank
        if best: return dict(status='最小可行组合',group=list(best),tested=tested)
    return dict(status='知识/转译/工时联合约束不可行',group=[],tested=tested)

def plan(p,limit=200000):
    """Priority sequential allocation, not global optimal staffing. Failed rows reserve no hours."""
    s=stage(p); remaining={e['id']:float(e['capacity']) for e in p['experts']}; R={}; roles={}; selected={}; results=[]
    for i in interfaces(p,s):
        ik=i['id']; out=search(p,s,ik,remaining,limit); group=out['group']; need=float(s['needs'].get(ik,16)); mh=float(s['min_hours'])
        if group:
            h={e:mh for e in group}; rest=need-mh*len(group)
            lead=next((e for e in group if s['B'].get(key(ik,e),0)==2),None)
            co=[e for e in group if s['B'].get(key(ik,e),0)==1][:2] if lead is None else []
            for e in sorted(group,key=lambda e:(-s['B'].get(key(ik,e),0),-(score(p,s,ik,e) or 0),e)):
                extra=min(max(0,rest),max(0,remaining[e]-h[e])); h[e]+=extra; rest-=extra
            for e in group:
                R[key(ik,e)]=round(h[e],8); remaining[e]-=h[e]
                roles[key(ik,e)]='转译牵头' if e==lead else '联合转译' if e in co else '专业支持'
            selected[ik]=group
        results.append(dict(i,**out,need=need))
    return dict(R=R,roles=roles,selected=selected,results=results,remaining=remaining)

def review(p):
    s=stage(p); report=legacy.summary(dict(p,version=1)); warns=report['warnings']
    for i in interfaces(p,s):
        ik=i['id']; group=[e['id'] for e in p['experts'] if s['R'].get(key(ik,e['id']),0)>1e-8]
        if group and (not requirements(p,s,ik) or any(gaps(p,s,ik,group).values()) or not bridge_ok(s,ik,group)):
            warns.append(i['label']+'：当前投入人员未满足V2知识/转译门槛')
        if any(0<s['R'].get(key(ik,e),0)<s['min_hours']-1e-8 for e in group): warns.append(i['label']+'：参与工时低于门槛')
    return report

def sync_c(p):
    s=stage(p)
    for i in interfaces(p,s):
        ik=i['id']
        for e in p['experts']:
            eid=e['id']; v=score(p,s,ik,eid)
            if v is not None: s['C'][key(ik,eid)]=0 if v==0 else 1 if v<.6 else 2 if v<1 else 3

def blank():
    p=legacy.demo(); p['name']='新建项目'; p['domains']=[{'id':'D1','name':'新领域','elements':[{'id':'e1','name':'新要素'}]}]; p['experts']=[];p['stages']=[dict(id='s1',name='阶段一',M={},K={},C={},R={},notes={},needs={},threshold=3)];p['active']='s1';return migrate(p)

def delete(p,kind,x):
    if kind=='domain':
        d=next(d for d in p['domains'] if d['id']==x); removed={e['id'] for e in d['elements']}
        if len(p['domains'])==1 or len(elements(p))==len(removed): raise ValueError('至少保留一个领域和要素')
        p['domains'].remove(d)
    elif kind=='element':
        if len(elements(p))==1: raise ValueError('至少保留一个要素')
        removed={x}
        for d in p['domains']: d['elements']=[e for e in d['elements'] if e['id']!=x]
    elif kind=='expert':
        p['experts']=[e for e in p['experts'] if e['id']!=x];p['H']={k:v for k,v in p['H'].items() if k.split('|')[0]!=x};removed=set()
    elif kind=='knowledge':
        p['knowledge']=[e for e in p['knowledge'] if e['id']!=x];p['H']={k:v for k,v in p['H'].items() if k.split('|')[1]!=x};removed=set()
    for s in p['stages']:
        for f in ['M','K','C','R','notes','needs','Q','B','roles','selected','T_tau','T_node']:
            s.setdefault(f,{})
            s[f]={k:v for k,v in s[f].items() if not (set(k.split('|')[:2]) & removed or kind=='expert' and f in ('C','R','B','roles') and k.split('|')[-1]==x or kind=='knowledge' and f=='Q' and k.split('|')[-1]==x)}
        if kind=='expert': s['selected']={k:[e for e in v if e!=x] for k,v in s['selected'].items()}
    validate(p)


def delete_stage(p, stage_id):
    """Delete one stage, preserving global project data and unrelated stages."""
    stages=p['stages']
    idx=next((i for i,s in enumerate(stages) if s['id']==stage_id),None)
    if idx is None: raise ValueError('阶段不存在')
    if len(stages)<=1: raise ValueError('至少保留一个阶段')
    stages.pop(idx)
    if p['active']==stage_id:
        p['active']=stages[min(idx,len(stages)-1)]['id']
    return p['active']
