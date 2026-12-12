"""Structural diagnostics only: ordinal dependency scores are NOT physical couplings."""
def weight(s,a,b):
    return s['M'].get(a+'|'+b,0) if a!=b else 0

def cluster(s,ids,k):
    """Deterministic average-link agglomeration, symmetric mean of directed weights."""
    groups=[[i] for i in ids];k=max(1,min(len(ids),int(k)))
    def affinity(a,b):return sum(weight(s,x,y)+weight(s,y,x) for x in a for y in b)/(2*len(a)*len(b))
    while len(groups)>k:
        candidates=[(affinity(a,b),-i,-j) for i,a in enumerate(groups) for j,b in enumerate(groups) if j>i]
        v,ni,nj=max(candidates);i,j=-ni,-nj
        groups[i]=groups[i]+groups[j];groups.pop(j)
    g={x:i for i,row in enumerate(groups) for x in row}
    total=sum(weight(s,a,b) for a in ids for b in ids)
    inside=sum(weight(s,a,b) for a in ids for b in ids if g[a]==g[b])
    return groups,inside,total

def sequence(s,ids):
    """Tarjan SCC then stable topological order of component DAG. Edge column -> row."""
    adj={a:[b for b in ids if weight(s,b,a)>0] for a in ids};index={};low={};stack=[];on=set();comps=[]
    def visit(v):
        index[v]=low[v]=len(index);stack.append(v);on.add(v)
        for u in adj[v]:
            if u not in index:visit(u);low[v]=min(low[v],low[u])
            elif u in on:low[v]=min(low[v],index[u])
        if low[v]==index[v]:
            c=[]
            while stack:
                u=stack.pop();on.remove(u);c.append(u)
                if u==v:break
            comps.append(sorted(c,key=ids.index))
    for v in ids:
        if v not in index:visit(v)
    idx={x:i for i,c in enumerate(comps) for x in c};out={i:set() for i in range(len(comps))};degree=[0]*len(comps)
    for a in ids:
        for b in adj[a]:
            i,j=idx[a],idx[b]
            if i!=j and j not in out[i]:out[i].add(j);degree[j]+=1
    order=[]
    while len(order)<len(comps):
        avail=[i for i,v in enumerate(degree) if v==0 and i not in order];i=min(avail,key=lambda i:min(ids.index(x) for x in comps[i]));order.append(i);degree[i]=-1
        for j in out[i]:degree[j]-=1
    return [comps[i] for i in order]

def indirect(s,targets,middle,sources):
    """DMM(target,middle) @ DMM(middle,source), diagonal self paths omitted."""
    return {(a,b):sum(weight(s,a,k)*weight(s,k,b) for k in middle if k!=a and k!=b) for a in targets for b in sources if a!=b}



def partition_metrics(s,groups):
    """Directed weights: row receives from column. Missing links count as zero."""
    n=len(groups); sizes=[len(g) for g in groups]
    sums=[[sum(weight(s,a,b) for a in x for b in y) for y in groups] for x in groups]
    pairs=[[sizes[i]*(sizes[j]-(i==j)) for j in range(n)] for i in range(n)]
    means=[[sums[i][j]/pairs[i][j] if pairs[i][j] else None for j in range(n)] for i in range(n)]
    total=sum(map(sum,sums));inside=sum(sums[i][i] for i in range(n));outside=total-inside
    ip=sum(pairs[i][i] for i in range(n));op=sum(map(sum,pairs))-ip
    ai=inside/ip if ip else None;ao=outside/op if op else None
    # Directed weighted modularity, relative to degree-preserving null model.
    q=sum(sums[i][i]/total - sum(sums[i])*sum(row[i] for row in sums)/total**2 for i in range(n)) if total else None
    return dict(groups=groups,inside=inside,outside=outside,total=total,inside_pairs=ip,outside_pairs=op,
                avg_in=ai,avg_out=ao,epsilon_s=ao/ai if ai and ao is not None else None,
                inside_ratio=inside/total if total else None, sums=sums,means=means,pairs=pairs,
                modularity=q,singletons=sum(x==1 for x in sizes),sizes=sizes)

def near_decomp(s,ids,k):
    groups,_,_=cluster(s,ids,k)
    return partition_metrics(s,groups)

def compare_partitions(s,ids,max_k=12):
    """Compare nontrivial cuts of the same average-link hierarchy. No universal optimum."""
    # Construct the hierarchy once; same linkage and deterministic tie-breaking as cluster().
    groups=[[i] for i in ids]; n=len(ids); results=[]
    limit=min(max_k,n-1)
    if limit<2:return results,None
    if not any(weight(s,a,b)>0 for a in ids for b in ids):return results,None
    # Cache pairwise cross sums, then update by addition after each merge.
    cross={(i,j):weight(s,ids[i],ids[j])+weight(s,ids[j],ids[i]) for i in range(n) for j in range(i+1,n)}
    active=list(range(n));members={i:[x] for i,x in enumerate(ids)}
    def key(a,b):return (min(a,b),max(a,b))
    while len(active)>=2:
        k=len(active)
        if k<=limit:results.append(partition_metrics(s,[members[i][:] for i in active]))
        if k==2:break
        _,ni,nj=max((cross[key(a,b)]/(2*len(members[a])*len(members[b])),-i,-j) for i,a in enumerate(active) for j,b in enumerate(active) if j>i)
        a,b=active[-ni],active[-nj]
        for c in active:
            if c not in (a,b):cross[key(a,c)]+=cross[key(b,c)]
        members[a]+=members[b];active.remove(b)
    results.sort(key=lambda r:len(r['groups']))
    # Avoid trivial fragmentation: require at least two multi-element modules and positive Q.
    eligible=[r for r in results if len(r['groups'])-r['singletons']>=2 and r['modularity'] is not None and r['modularity']>1e-12]
    recommended=max(eligible,key=lambda r:(round(r['modularity'],12),-r['singletons'],-len(r['groups']))) if eligible else None
    return results,recommended
