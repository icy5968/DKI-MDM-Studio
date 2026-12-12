"""Data model and capacity-constrained interface resource allocation (standard library)."""
import math, uuid, copy, re

def uid(): return uuid.uuid4().hex[:10]
def key(row,col): return f'{row}|{col}'
def elements(p): return [(d['id'], d['name'], e['id'], e['name']) for d in p['domains'] for e in d['elements']]
def stage(p): return next(s for s in p['stages'] if s['id']==p['active'])
def interfaces(p, s=None):
    s=s or stage(p); es={e[2]:e for e in elements(p)}; out=[]
    for k,v in s['K'].items():
        a,b=k.split('|'); m=s['M'].get(k,0)
        if a in es and b in es and es[a][0]!=es[b][0] and m>0 and v>=s['threshold']:
            out.append(dict(id=k,label=f'{es[b][3]} → {es[a][3]}',source=es[b][1],target=es[a][1],K=v,M=m))
    return sorted(out,key=lambda x:(-x['K'],-x['M'],x['id']))

def demo():
    ds=[('G','医学目标',[('g1','运动功能康复'),('g2','临床评价')]),('N','神经系统',[('n1','运动网络'),('n2','神经血管耦合')]),('V','观测指标',[('v1','脑电特征'),('v2','脑血氧')]),('T','技术器件',[('t1','EEG电极'),('t2','fNIRS探头')]),('M','模型算法',[('m1','动力学模型'),('m2','状态估计')]),('P','研究过程',[('p1','联合实验'),('p2','临床验证')]),('O','研究组织',[('o1','医学团队'),('o2','工程团队')])]
    p={'version':1,'name':'非侵入式脑机接口示例','domains':[dict(id=i,name=n,elements=[dict(id=x,name=y) for x,y in es]) for i,n,es in ds], 'experts':[dict(id=i,name=n,capacity=h) for i,n,h in [('a','医学专家',16),('b','神经科学家',22),('c','系统科学家',24),('d','器件工程师',18),('e','算法专家',20),('f','接口协调人员',10)]], 'stages':[], 'active':'s1'}
    M={key(a,b):v for a,b,v in [('n1','g1',3),('v1','n1',3),('v2','n2',3),('t1','v1',3),('t2','v2',3),('m1','n1',3),('m2','v1',3),('m2','t1',2),('g2','m2',2),('p1','t1',2),('p1','m2',2),('p1','o1',3),('p1','o2',3),('p2','g2',3),('p2','p1',3),('o1','p2',2),('n2','n1',2),('m2','m1',3),('g2','g1',2),('t2','t1',1),('o2','o1',2)]}
    ks=[('s1','研究初期',{key(a,b):v for a,b,v in [('v1','n1',3),('t1','v1',3),('m1','n1',3),('g2','m2',3),('v2','n2',2)]}),('s2','技术研发',{key(a,b):v for a,b,v in [('v1','n1',1),('t1','v1',3),('m2','v1',3),('m2','t1',3),('p1','t1',3)]}),('s3','临床验证',{key(a,b):v for a,b,v in [('g2','m2',3),('p2','g2',3),('o1','p2',3),('p1','m2',2)]})]
    skills={'v1|n1':[2,3,3,2,1,1],'t1|v1':[0,2,3,3,2,1],'m1|n1':[1,3,3,0,3,1],'g2|m2':[3,2,2,0,3,1],'m2|v1':[1,2,3,2,3,1],'m2|t1':[0,1,2,3,3,1],'p1|t1':[1,1,2,3,2,2],'p2|g2':[3,2,1,1,2,2],'o1|p2':[3,1,2,1,1,3]}
    for sid,n,K in ks:
        s=dict(id=sid,name=n,M=copy.deepcopy(M),K=K,C={},R={},notes={},needs={},threshold=3)
        for ik,vals in skills.items():
            for ex,v in zip(p['experts'],vals): s['C'][key(ik,ex['id'])]=v
        for i in interfaces(p,s): s['needs'][i['id']]=24; s['notes'][i['id']]='待双方共同确认交付成果及验收标准。'
        p['stages'].append(s)
    return p

def validate(p):
    if not isinstance(p,dict) or p.get('version')!=1: raise ValueError('项目格式不受支持')
    ids=set(); domain_ids=set()
    def ident(x,seen):
        if not isinstance(x,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',x) or x in seen: raise ValueError('标识为空、重复或包含非法字符')
        seen.add(x)
    if not p['domains'] or not p['stages']: raise ValueError('至少需要一个领域和阶段')
    for d in p['domains']:
        ident(d['id'],domain_ids)
        for e in d['elements']: ident(e['id'],ids)
    if not ids: raise ValueError('至少需要一个要素')
    exids=set()
    for e in p['experts']:
        ident(e['id'],exids)
        if not isinstance(e['capacity'],(int,float)) or not math.isfinite(e['capacity']) or e['capacity']<0: raise ValueError('专家工时必须为非负有限数值')
    sid=set(); ds={e[2]:e[0] for e in elements(p)}
    for s in p['stages']:
        ident(s['id'],sid)
        if s['threshold'] not in (1,2,3): raise ValueError('阈值须为1—3')
        for name in ['M','K','C','R','notes','needs']:
            if not isinstance(s[name],dict): raise ValueError('矩阵数据格式错误')
            for k,v in s[name].items():
                parts=k.split('|'); expected=3 if name in ['C','R'] else 2
                if len(parts)!=expected or any(x not in ids for x in parts[:2]) or (expected==3 and parts[2] not in exids): raise ValueError('存在已失效的要素或专家引用')
                if name=='notes':
                    if not isinstance(v,str): raise ValueError('接口备注必须是文本')
                    continue
                if not isinstance(v,(int,float)) or not math.isfinite(v) or v<0: raise ValueError('矩阵值必须为非负有限数值')
                if name in ['M','K','C'] and v not in (0,1,2,3): raise ValueError('M/K/C只允许0—3整数')
                if name in ['M','K'] and parts[0]==parts[1] and v: raise ValueError('自身依赖不计入矩阵')
                if name=='K' and v and (ds[parts[0]]==ds[parts[1]] or not s['M'].get(k,0)): raise ValueError('K只能标记已有跨领域依赖')
    if p['active'] not in sid: raise ValueError('阶段不存在')
    return p

def allocate(p):
    """Deterministic greedy heuristic. Each hour is given to the eligible pair with
    highest priority × remaining fraction × skill. Capacity and demand are hard bounds.
    No claim of global optimality or minimum multi-disciplinary staffing."""
    validate(p); s=stage(p); ints=interfaces(p,s); ex=p['experts']; R={}
    cap={e['id']:float(e['capacity']) for e in ex}; need={i['id']:float(s['needs'].get(i['id'],16)) for i in ints}; rem=need.copy()
    # Unit allocation, adaptive step for huge budgets to bound runtime.
    step=max(1.0,sum(cap.values())/30000)
    for _ in range(60000):
        best=None
        for i in ints:
            k=i['id']
            if rem[k]<=1e-8 or need[k]<=0: continue
            for e in ex:
                eid=e['id']; sk=s['C'].get(key(k,eid),0)
                if cap[eid]<=1e-8 or not sk: continue
                score=i['K']*(rem[k]/need[k])*sk
                if best is None or score>best[0]: best=(score,k,eid)
        if best is None: break
        _,k,eid=best; h=min(step,cap[eid],rem[k]); rk=key(k,eid)
        R[rk]=R.get(rk,0)+h; cap[eid]-=h; rem[k]-=h
    return {k:round(v,6) for k,v in R.items()}

def summary(p):
    validate(p); s=stage(p); ints=interfaces(p,s); ex=p['experts']; rows=[]; warnings=[]; load={e['id']:0 for e in ex}
    for i in ints:
        k=i['id']; need=s['needs'].get(k,16); actual=0
        for e in ex:
            eid=e['id']; h=s['R'].get(key(k,eid),0); actual+=h; load[eid]+=h
            if h and not s['C'].get(key(k,eid),0): warnings.append(f"{i['label']}：{e['name']} 能力未匹配但已分配工时")
        rows.append(dict(**i,need=need,allocated=actual,gap=max(0,need-actual)))
        if actual>need+1e-6: warnings.append(f"{i['label']}：工时超过需求")
    for e in ex:
        if load[e['id']]>e['capacity']+1e-6: warnings.append(f"{e['name']}：超出可用工时")
    return dict(interfaces=rows,load=load,warnings=warnings,total=sum(load.values()))
