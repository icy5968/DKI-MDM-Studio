"""V2.3: descriptive time-scale diagnostics, not a dynamical model."""
import math, statistics
import analysis_tools as at

UNITS={'ms':.001,'s':1.,'min':60.,'h':3600.,'d':86400.,'week':604800.}
KINDS=('生理响应','物理传输','计算处理','任务协调','其他同类过程')
BASES=('实测','模型估计','专家估计','假设演示')
NODE_KINDS=('生理状态变化','器件状态变化','计算状态变化','组织状态变化','其他同类状态')

def record(value,unit,kind,basis,note='',node=False):
    v=float(value)*UNITS[unit]
    r=dict(seconds=v,kind=kind,basis=basis,note=note)
    validate_record(r,node)
    return r

def validate_record(r,node=False):
    if not isinstance(r,dict) or type(r.get('seconds')) not in (int,float) or not math.isfinite(r['seconds']) or not 1e-12<=r['seconds']<=1e15:
        raise ValueError('时间必须为正有限数值（10^-12 至 10^15 秒）')
    if r.get('kind') not in (NODE_KINDS if node else KINDS) or r.get('basis') not in BASES or not isinstance(r.get('note',''),str):
        raise ValueError('时间记录类型、依据或备注无效')

def layers(mapping,key):
    """Read old single-record or new type-indexed representation without mutation."""
    r=mapping.get(key,{})
    if isinstance(r,dict) and 'seconds' in r:
        return {r['kind']:r}
    return r

def get_record(s,field,key,kind):
    return layers(s.get(field,{}),key).get(kind)

def migrate_stage(s):
    for field in ('T_tau','T_node'):
        mapping=s.setdefault(field,{})
        if not isinstance(mapping,dict):raise ValueError('时间矩阵格式错误')
        for key in list(mapping):
            mapping[key]=layers(mapping,key)

def put_record(s,field,key,r):
    validate_record(r,field=='T_node')
    mapping=s.setdefault(field,{})
    mapping[key]=dict(layers(mapping,key));mapping[key][r['kind']]=dict(r)

def remove_record(s,field,key,kind):
    mapping=s.setdefault(field,{})
    old=dict(layers(mapping,key));old.pop(kind,None)
    if old:mapping[key]=old
    else:mapping.pop(key,None)

def edge_state(s,key,kind,measured=False):
    if not s['M'].get(key,0):return 'off'
    rs=layers(s.get('T_tau',{}),key);r=rs.get(kind)
    if r is None:return 'foreign' if rs else 'missing'
    if measured and r['basis']!='实测':return 'excluded'
    return 'known'

def batch_edges(s,keys,r,overwrite=False):
    # Validate everything before changing a stage. No implicit M creation.
    validate_record(r)
    keys=list(dict.fromkeys(keys))
    if any(not s['M'].get(key,0) for key in keys):raise ValueError('存在非零M关系之外的记录')
    written=skipped=0
    for key in keys:
        if get_record(s,'T_tau',key,r['kind']) is not None and not overwrite:skipped+=1;continue
        put_record(s,'T_tau',key,r);written+=1
    return written,skipped

def validate_stage(s,ids):
    for name in ('T_tau','T_node'):
        mapping=s.get(name,{})
        if not isinstance(mapping,dict):raise ValueError('时间矩阵格式错误')
        for key,r in mapping.items():
            a=key.split('|')
            if name=='T_tau':
                if len(a)!=2 or any(x not in ids for x in a) or a[0]==a[1] or not s['M'].get(key,0):raise ValueError('时间记录必须对应已有非零结构依赖：'+key)
            elif len(a)!=1 or key not in ids:raise ValueError('状态时间引用无效：'+key)
            rs=layers(mapping,key)
            if not isinstance(rs,dict):raise ValueError('时间层格式错误')
            for kind,rec in rs.items():
                validate_record(rec,name=='T_node')
                if kind!=rec['kind']:raise ValueError('时间层名称与记录类型不一致')

def selected(r,kind,measured):
    return r is not None and r['kind']==kind and (not measured or r['basis']=='实测')

def summarize(xs):
    """Median on log scale; observed extremes retained, not confidence intervals."""
    return dict(n=len(xs),median=math.exp(statistics.median([math.log(x) for x in xs])) if xs else None,lo=min(xs) if xs else None,hi=max(xs) if xs else None)

def analyze(s,groups,kind,window,measured=False):
    if not math.isfinite(window) or window<=0:raise ValueError('观测窗口必须大于0')
    p=at.partition_metrics(s,groups);n=len(groups)
    bins=[[[] for _ in groups] for _ in groups]; counts=[[0]*n for _ in groups]; known=[[0]*n for _ in groups]; active=[[0]*n for _ in groups]; unknown=[[0]*n for _ in groups]; active_count=0; known_count=0; total_count=0; foreign_count=0; missing_count=0; excluded_count=0; basis_counts={b:0 for b in BASES}
    # Distinguish missing data, other kinds and non-measured observations; other kinds are never used in time statistics.
    for i,g in enumerate(groups):
        for j,h in enumerate(groups):
            for a in g:
                for b in h:
                    w=at.weight(s,a,b)
                    if not w:continue
                    total_count+=1;counts[i][j]+=1;key=a+'|'+b;r=get_record(s,'T_tau',key,kind)
                    state=edge_state(s,key,kind,measured)
                    if state=='missing':missing_count+=1
                    elif state=='foreign':foreign_count+=1
                    elif state=='excluded':excluded_count+=1
                    if not selected(r,kind,measured):unknown[i][j]+=w;continue
                    known_count+=1;basis_counts[r['basis']]+=1;known[i][j]+=w;t=r['seconds'];bins[i][j].append(t)
                    if t<=window:active[i][j]+=w;active_count+=1
    ins=[x for i in range(n) for x in bins[i][i]];outs=[x for i in range(n) for j in range(n) if i!=j for x in bins[i][j]]
    si,so=summarize(ins),summarize(outs);ti,to=si['median'],so['median']
    ratio=ti/to if ti is not None and to is not None else None
    # Coverage is relative to ALL nonzero M edges in chosen scope; not estimated probability.
    return dict(structure=p,inside=si,outside=so,epsilon_tau=ratio,range_separated=si['hi']<so['lo'] if ins and outs else None,
        medians=[[summarize(x)['median'] for x in row] for row in bins],counts=counts,known=known,active=active,unknown=unknown,
        sample_counts=[[len(x) for x in row] for row in bins],total_count=total_count,known_count=known_count,active_count=active_count,
        missing_count=missing_count,foreign_count=foreign_count,excluded_count=excluded_count,
        basis_counts=basis_counts,coverage=known_count/total_count if total_count else None,window=window,kind=kind,measured=measured)

def node_rows(s,ids,kind,window,measured=False):
    """Relative to a user-defined reference window; decade bands are descriptive."""
    out=[]
    for x in ids:
        r=get_record(s,'T_node',x,kind)
        if not selected(r,kind,measured):out.append((x,None,'未纳入'));continue
        t=r['seconds'];ratio=t/window
        label='快（≤0.1×窗口）' if ratio<=.1 else '慢（≥10×窗口）' if ratio>=10 else '中间尺度'
        out.append((x,t,label))
    return out
