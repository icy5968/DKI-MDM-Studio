"""Native desktop time-scale workspace; all time data are stage-local."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import csv, math
import time_tools as tt
import analysis_tools as at
import model as m
from i18n import tr, localize_message, canonical_combo, language

def time_label(v):
    if v is None:
        return '—'
    v = float(f'{v:.12g}')
    for u in ('week', 'd', 'h', 'min', 's', 'ms'):
        if v >= tt.UNITS[u]:
            return f'{v / tt.UNITS[u]:.3g} {u}'
    return f'{v:.3g} s'

def ratio(v):
    return '—' if v is None else f'{v:.3g}'

class TimeMixin:

    def build_time(self):
        f = self.tabs[tr('多尺度分析')]
        self.tm_scope = tk.StringVar(value=tr('全部'))
        self.tm_kind = tk.StringVar(value=tt.KINDS[0])
        self.tm_node_kind = tk.StringVar(value=tt.NODE_KINDS[0])
        self.tm_measured = tk.BooleanVar()
        self.tm_k = tk.IntVar(value=3)
        self.tm_window = tk.StringVar(value='1')
        self.tm_unit = tk.StringVar(value='h')
        self.tm_filter = tk.StringVar(value=tr('时间中位数'))
        self.tm_current = None
        self.tm_context = None
        self.tm_display_kind = tk.StringVar()
        self.tm_list_filter = tk.StringVar(value=tr('全部依赖'))
        self.tm_search = tk.StringVar()
        top = ttk.Frame(f)
        top.pack(fill='x', pady=3)
        ttk.Label(top, text=tr('分析范围')).pack(side='left')
        self.tm_scopebox = ttk.Combobox(top, textvariable=self.tm_scope, state='readonly', width=18)
        self.tm_scopebox.pack(side='left', padx=5)
        self.tm_scopebox.bind('<<ComboboxSelected>>', lambda e: self.refresh_time())
        ttk.Label(top, text=tr('关系时间类型')).pack(side='left')
        self.tm_kindbox = ttk.Combobox(top, textvariable=self.tm_display_kind, state='readonly', width=34 if language() == 'en' else 23)
        self.tm_kindbox.pack(side='left', padx=5)
        self.tm_kindbox.bind('<<ComboboxSelected>>', self.tm_choose_kind)
        ttk.Checkbutton(top, text=tr('仅实测'), variable=self.tm_measured, command=self.refresh_time).pack(side='left', padx=6)
        ttk.Button(top, text=tr('计算 / 更新'), command=self.refresh_time, style='Accent.TButton').pack(side='right')
        controls = ttk.Frame(f)
        controls.pack(fill='x', pady=3)
        ttk.Label(controls, text=tr('聚类数')).pack(side='left')
        self.tm_spin = ttk.Spinbox(controls, from_=1, to=100, width=5, textvariable=self.tm_k, command=self.refresh_time)
        self.tm_spin.pack(side='left', padx=4)
        self.tm_spin.bind('<Return>', lambda e: self.refresh_time())
        ttk.Button(controls, text=tr('采用结构分析推荐组数'), command=self.tm_recommend).pack(side='left', padx=5)
        ttk.Label(controls, text=tr('参考时间窗口')).pack(side='left', padx=(10, 3))
        en = ttk.Entry(controls, textvariable=self.tm_window, width=10)
        en.pack(side='left')
        en.bind('<Return>', lambda e: self.refresh_time())
        b = ttk.Combobox(controls, textvariable=self.tm_unit, values=list(tt.UNITS), state='readonly', width=5)
        b.pack(side='left', padx=3)
        b.bind('<<ComboboxSelected>>', lambda e: self.refresh_time())
        self.tm_status = ttk.Label(f, wraplength=1080)
        self.tm_status.pack(anchor='w', pady=4)
        self.tm_nb = ttk.Notebook(f)
        self.tm_nb.pack(fill='both', expand=True)
        self.tm_tabs = {}
        for name in (tr('时间尺度 Tτ'), tr('要素特征时间'), tr('联合诊断'), tr('模块多尺度矩阵'), tr('窗口比较'), tr('数据记录 / 导出')):
            t = ttk.Frame(self.tm_nb, padding=4)
            self.tm_nb.add(t, text=name)
            self.tm_tabs[name] = t
        t = self.tm_tabs[tr('时间尺度 Tτ')]
        ttk.Label(t, text=tr('行依赖列；双击已有 M>0 的格子填写时间、类型、依据与备注。灰色—：无依赖；黄色待填：未录入；紫色其他层：已有其他类型；红色已筛除：非实测；青色：当前层有效时间。')).pack(anchor='w', pady=3)
        self.tm_matrix = self.matrix_cls(t, self)
        self.tm_matrix.pack(fill='both', expand=True)
        t = self.tm_tabs[tr('要素特征时间')]
        b = ttk.Frame(t)
        b.pack(fill='x')
        ttk.Label(b, text=tr('状态时间类型')).pack(side='left')
        c = canonical_combo(b, self.tm_node_kind, tt.NODE_KINDS, width=29 if language() == 'en' else 20)
        c.pack(side='left', padx=5)
        c.bind('<<ComboboxSelected>>', lambda e: self.refresh_time(), add='+')
        ttk.Button(b, text=tr('编辑所选要素'), command=self.tm_edit_node).pack(side='left')
        ttk.Label(t, text=tr('状态特征时间与关系响应时间分开记录。快慢以参考窗口为基准，不由M评分推断。')).pack(anchor='w', pady=5)
        self.tm_nodes = self.an_tree(t, [('name', tr('研究要素'), 260), ('domain', tr('所属领域'), 160), ('time', tr('特征时间'), 130), ('kind', tr('类型'), 140), ('basis', tr('依据'), 100), ('class', tr('尺度分类'), 200)])
        self.tm_nodes.bind('<Double-1>', lambda e: self.tm_edit_node())
        t = self.tm_tabs[tr('联合诊断')]
        cards = ttk.Frame(t)
        cards.pack(fill='x', pady=4)
        self.tm_vars = []
        for i, name in enumerate((tr('结构弱耦合 εs'), tr('组内时间中位数'), tr('组间时间中位数'), tr('时间尺度比 ετ'), tr('可比时间覆盖率'))):
            box = ttk.LabelFrame(cards, text=name, padding=6)
            box.grid(row=0, column=i, sticky='nsew', padx=3)
            cards.columnconfigure(i, weight=1)
            v = tk.StringVar(value='—')
            self.tm_vars.append(v)
            ttk.Label(box, textvariable=v, font=(self.font[0], 16, 'bold')).pack(anchor='w')
        self.tm_diag = tk.Text(t, wrap='word', height=13)
        ys = ttk.Scrollbar(t, orient='vertical', command=self.tm_diag.yview)
        self.tm_diag.configure(yscrollcommand=ys.set)
        ys.pack(side='right', fill='y')
        self.tm_diag.pack(fill='both', expand=True)
        self.tm_diag.configure(state='disabled')
        t = self.tm_tabs[tr('模块多尺度矩阵')]
        b = ttk.Frame(t)
        b.pack(fill='x')
        for mode in (tr('时间中位数'), tr('已知窗口内权重'), tr('未纳入权重'), tr('可比记录数')):
            ttk.Radiobutton(b, text=mode, value=mode, variable=self.tm_filter, command=self.tm_show_blocks).pack(side='left', padx=4)
        self.tm_blocks = self.matrix_cls(t, self)
        self.tm_blocks.pack(fill='both', expand=True)
        t = self.tm_tabs[tr('窗口比较')]
        ttk.Label(t, text=tr('固定结构分组，比较参考窗口的 0.01、0.1、1、10、100 倍。只统计可比且 τ≤窗口的已知关系。')).pack(anchor='w', pady=5)
        self.tm_sweep = self.an_tree(t, [('window', tr('观察窗口'), 160), ('count', tr('窗口内关系 / 可比'), 180), ('in', tr('组内窗口权重'), 150), ('out', tr('组间窗口权重'), 150), ('weight', tr('窗口内权重 / 可比权重'), 220), ('unknown', tr('未纳入权重'), 150)])
        ttk.Button(t, text=tr('导出窗口比较 CSV'), command=self.tm_export_sweep).pack(anchor='e', pady=4)
        t = self.tm_tabs[tr('数据记录 / 导出')]
        b = ttk.Frame(t)
        b.pack(fill='x')
        ttk.Button(b, text=tr('编辑所选关系'), command=self.tm_edit_edge_row).pack(side='left')
        ttk.Button(b, text=tr('批量赋值'), command=self.tm_batch).pack(side='left', padx=5)
        ttk.Button(b, text=tr('全选当前列表'), command=lambda: self.tm_records.selection_set(self.tm_records.get_children())).pack(side='left', padx=5)
        ttk.Button(b, text=tr('导出全部时间层 CSV'), command=self.tm_export).pack(side='left', padx=5)
        ttk.Button(b, text=tr('导出联合诊断 CSV'), command=self.tm_export_diag).pack(side='right')
        b = ttk.Frame(t)
        b.pack(fill='x', pady=4)
        ttk.Label(b, text=tr('列表状态')).pack(side='left')
        cb = ttk.Combobox(b, textvariable=self.tm_list_filter, values=(tr('全部依赖'), tr('当前层待填'), tr('当前层已有'), tr('仅实测筛除')), state='readonly', width=16)
        cb.pack(side='left', padx=5)
        cb.bind('<<ComboboxSelected>>', lambda e: self.tm_refresh_records())
        ttk.Label(b, text=tr('搜索要素')).pack(side='left')
        en = ttk.Entry(b, textvariable=self.tm_search, width=24)
        en.pack(side='left', padx=5)
        en.bind('<KeyRelease>', lambda e: self.tm_refresh_records())
        self.tm_list_info = ttk.Label(b)
        self.tm_list_info.pack(side='left', padx=6)
        self.tm_records = self.an_tree(t, [('edge', tr('来源 → 目标'), 320), ('m', 'M', 45), ('time', tr('当前层时间'), 110), ('state', tr('当前层状态'), 130), ('basis', tr('依据'), 100), ('layers', tr('已存时间类型'), 200), ('note', tr('当前层说明'), 300)])
        self.tm_records.configure(selectmode='extended')
        self.tm_records.bind('<Double-1>', lambda e: self.tm_edit_edge_row())
        ttk.Label(t, text=tr('Ctrl/Shift 多选；批量赋值只作用于选中关系和当前时间层，默认跳过已有记录。'), wraplength=1100).pack(anchor='w', pady=4)
        ttk.Label(f, text=tr('仅比较同类时间；覆盖率以当前范围全部非零M关系为分母。时间比例及窗口统计是描述性初筛，不证明Simon近可分解性。'), wraplength=1100).pack(anchor='w', pady=3)

    def tm_data(self):
        es = m.elements(self.p)
        return (self.s(), [e[2] for e in es if self.tm_scope.get() in (tr('全部'), e[1])], {e[2]: e[3] for e in es}, {e[2]: e[1] for e in es})

    def tm_recommend(self):
        s, ids, _, _ = self.tm_data()
        if len(ids) > 200:
            return messagebox.showinfo(tr('推荐'), tr('请将范围缩小至200要素以内。'), parent=self)
        _, r = at.compare_partitions(s, ids)
        if r:
            self.tm_k.set(len(r['groups']))
            self.refresh_time()
        else:
            messagebox.showinfo(tr('推荐'), tr('未找到符合模块度推荐条件的划分。'), parent=self)

    def refresh_time(self):
        opts = [tr('全部')] + [d['name'] for d in self.p['domains']]
        self.tm_scopebox['values'] = opts
        if self.tm_scope.get() not in opts:
            self.tm_scope.set(tr('全部'))
        s, ids, names, domains = self.tm_data()
        self.tm_current = None
        self.tm_spin.configure(to=max(1, len(ids)))
        keys = [m.key(a, b) for a in ids for b in ids if at.weight(s, a, b)]
        counts = {k: sum((tt.get_record(s, 'T_tau', key, k) is not None for key in keys)) for k in tt.KINDS}
        context = (id(self.p), s['id'])
        if context != self.tm_context:
            self.tm_context = context
            if not counts.get(self.tm_kind.get(), 0) and any(counts.values()):
                self.tm_kind.set(max(tt.KINDS, key=counts.get))
        labels = [f"{tr(k)}{tr('（')}{counts[k]}{tr('）')}" for k in tt.KINDS]
        self.tm_kindbox['values'] = labels
        self.tm_kindbox.current(tt.KINDS.index(self.tm_kind.get()))
        kind = self.tm_kind.get()
        measured = self.tm_measured.get()

        def state(a, b):
            return 'diag' if a == b else tt.edge_state(s, m.key(a, b), kind, measured)

        def val(a, b):
            r = tt.get_record(s, 'T_tau', m.key(a, b), kind)
            return r['seconds'] if state(a, b) == 'known' else None
        self.tm_matrix.show('Tτ ' + tr(kind), [(x, names[x]) for x in ids], [(x, names[x]) for x in ids], val, kind='time', edit=self.tm_edit_edge, hint=tr('双击非零M关系，编辑当前时间层；CSV数值为秒'), highlight=state)
        self.tm_refresh_records()
        self.tm_nodes.delete(*self.tm_nodes.get_children())
        try:
            window = float(self.tm_window.get()) * tt.UNITS[self.tm_unit.get()]
            if not math.isfinite(window) or not 1e-12 <= window <= 1000000000000000.0:
                raise ValueError()
            k = max(1, min(len(ids), self.tm_k.get()))
            self.tm_k.set(k)
        except (ValueError, tk.TclError, KeyError):
            self.tm_status.config(text=tr('请输入有效的正时间窗口和聚类数，然后点击计算。'))
            self.tm_clear_diag()
            return
        for x, t, label in tt.node_rows(s, ids, self.tm_node_kind.get(), window, self.tm_measured.get()):
            r = tt.get_record(s, 'T_node', x, self.tm_node_kind.get()) or {}
            self.tm_nodes.insert('', 'end', iid=x, values=(names[x], domains[x], time_label(r.get('seconds')), tr(r.get('kind', '—')), tr(r.get('basis', '—')), tr(label)))
        if not ids:
            self.tm_status.config(text=tr('当前范围无要素。'))
            self.tm_clear_diag()
            return
        groups = at.cluster(s, ids, k)[0]
        r = tt.analyze(s, groups, self.tm_kind.get(), window, self.tm_measured.get())
        self.tm_current = r
        self.tm_status.config(text=f"{len(ids)}{tr(' 个要素 / ')}{len(groups)}{tr(' 组 · ')}{tr(r['kind'])}{tr(' · 可比记录 ')}{r['known_count']}/{r['total_count']}{tr(' · 窗口 ')}{time_label(window)}" + (f"{tr(' | 无可比记录：未填 ')}{r['missing_count']}{tr('，其他层 ')}{r['foreign_count']}{tr('，非实测 ')}{r['excluded_count']}{tr('；可切换时间层或录入。')}" if not r['known_count'] else ''))
        for v, x in zip(self.tm_vars, [ratio(r['structure']['epsilon_s']), time_label(r['inside']['median']), time_label(r['outside']['median']), ratio(r['epsilon_tau']), '—' if r['coverage'] is None else f"{r['coverage']:.1%}"]):
            v.set(x)
        lines = [f"{tr('结构分组规模：')}{' / '.join(map(str, r['structure']['sizes']))}{tr('；组内依赖权重占比：')}{ratio(r['structure']['inside_ratio'])}{tr('。')}", f"{tr('组内可比关系 ')}{r['inside']['n']}{tr(' 条；范围 ')}{time_label(r['inside']['lo'])} – {time_label(r['inside']['hi'])}{tr('。')}", f"{tr('组间可比关系 ')}{r['outside']['n']}{tr(' 条；范围 ')}{time_label(r['outside']['lo'])} – {time_label(r['outside']['hi'])}{tr('。')}", f"{tr('未填写 ')}{r['missing_count']}{tr(' 条；其他时间类型 ')}{r['foreign_count']}{tr(' 条；因仅实测筛选排除 ')}{r['excluded_count']}{tr(' 条。')}", tr('已纳入记录依据：') + ' / '.join((f"{tr(b)} {n}{tr('条')}" for b, n in r['basis_counts'].items())) + tr('。'), f"{tr('已知可比记录中，τ ≤ 窗口的关系 ')}{r['active_count']}/{r['known_count']}{tr(' 条。')}", tr('样本范围完全分离（组内最大 < 组间最小）：') + (tr('是') if r['range_separated'] else tr('否') if r['range_separated'] is False else tr('数据不足')), '', tr('εs = 平均组间依赖评分 / 平均组内依赖评分（基于M）；ετ = 组内时间中位数 / 组间时间中位数（对数尺度取中位数后还原）。'), tr('较小的比值提示候选结构弱耦合及较快的组内响应。若覆盖不足、时间范围重叠、依据不一致，则不能作全系统推断。没有统一判定阈值。'), tr('窗口内权重仅统计已知且 τ≤窗口的M评分，不是动态增益、实际响应幅度或因果效应。')]
        self.tm_set_diag('\n'.join(lines))
        self.tm_show_blocks()
        self.tm_update_sweep(s, groups, r)

    def tm_set_diag(self, text):
        self.tm_diag.configure(state='normal')
        self.tm_diag.delete('1.0', 'end')
        self.tm_diag.insert('1.0', text)
        self.tm_diag.configure(state='disabled')

    def tm_clear_diag(self):
        for v in self.tm_vars:
            v.set('—')
        self.tm_set_diag(tr('暂无有效结果。'))
        self.tm_sweep.delete(*self.tm_sweep.get_children())
        self.tm_sweep_data = []
        self.tm_blocks.show(tr('模块多尺度'), [], [], lambda a, b: None)

    def tm_update_sweep(self, s, groups, r):
        self.tm_sweep.delete(*self.tm_sweep.get_children())
        self.tm_sweep_data = []
        for factor in (0.01, 0.1, 1, 10, 100):
            a = tt.analyze(s, groups, r['kind'], r['window'] * factor, r['measured'])
            n = len(groups)
            inside = sum((a['active'][i][i] for i in range(n)))
            total = sum(map(sum, a['active']))
            known = sum(map(sum, a['known']))
            unknown = sum(map(sum, a['unknown']))
            row = [a['window'], a['active_count'], a['known_count'], inside, total - inside, total, known, unknown]
            self.tm_sweep_data.append(row)
            self.tm_sweep.insert('', 'end', values=(time_label(row[0]), f'{row[1]} / {row[2]}', inside, total - inside, f'{total} / {known}', unknown))

    def tm_export_sweep(self):
        if not self.tm_current:
            return messagebox.showinfo(tr('导出'), tr('请先计算。'), parent=self)
        r = self.tm_current
        self.tm_csv(tr('时间窗口比较.csv'), [[tr('阶段'), self.s()['name']], [tr('类型'), tr(r['kind'])], [tr('仅实测'), r['measured']], [tr('聚类组数'), len(r['structure']['groups'])], [tr('窗口秒'), tr('窗口内记录数'), tr('可比记录数'), tr('组内窗口权重'), tr('组间窗口权重'), tr('窗口内总权重'), tr('可比总权重'), tr('未纳入权重')]] + self.tm_sweep_data)

    def tm_show_blocks(self):
        r = self.tm_current
        if not r:
            return
        mode = self.tm_filter.get()
        key = {tr('时间中位数'): 'medians', tr('已知窗口内权重'): 'active', tr('未纳入权重'): 'unknown', tr('可比记录数'): 'sample_counts'}[mode]
        v = r[key]
        groups = r['structure']['groups']
        rows = [(i, f"{tr('模块 ')}{i + 1}{tr('（')}{len(g)}{tr('项）')}") for i, g in enumerate(groups)]
        scale = max([1] + [x for rr in v for x in rr if x is not None])
        self.tm_blocks.show(mode, rows, rows, lambda a, b: v[a][b] if key != 'active' or r['sample_counts'][a][b] else None, scale=scale, kind='time' if key == 'medians' else 'normal', groups=[[i] for i in range(len(groups))], hint=tr('行依赖列；时间缺失不填零；时间CSV统一为秒'))

    def tm_edit_edge(self, a, b, old=None):
        s, ids, names, _ = self.tm_data()
        if not at.weight(s, a, b):
            return messagebox.showinfo(tr('时间记录'), tr('请先在M矩阵中建立非零依赖。'), parent=self)
        self.tm_dialog(s, 'T_tau', m.key(a, b), names[b] + ' → ' + names[a])

    def tm_edit_edge_row(self):
        sel = self.tm_records.selection()
        if sel:
            self.tm_edit_edge(*sel[0].split('|'))

    def tm_edit_node(self):
        sel = self.tm_nodes.selection()
        if sel:
            s, _, names, _ = self.tm_data()
            self.tm_dialog(s, 'T_node', sel[0], names[sel[0]])

    def tm_choose_kind(self, event=None):
        i = self.tm_kindbox.current()
        if i >= 0:
            self.tm_kind.set(tt.KINDS[i])
            self.refresh_time()

    def tm_refresh_records(self):
        s, ids, names, _ = self.tm_data()
        kind = self.tm_kind.get()
        query = self.tm_search.get().strip().casefold()
        mode = self.tm_list_filter.get()
        old = set(self.tm_records.selection())
        self.tm_records.delete(*self.tm_records.get_children())
        for a in ids:
            for b in ids:
                w = at.weight(s, a, b)
                if not w:
                    continue
                key = m.key(a, b)
                r = tt.get_record(s, 'T_tau', key, kind)
                state = tt.edge_state(s, key, kind, self.tm_measured.get())
                label = names[b] + ' → ' + names[a]
                if query and query not in label.casefold():
                    continue
                if mode == tr('当前层待填') and r is not None or (mode == tr('当前层已有') and r is None) or (mode == tr('仅实测筛除') and state != 'excluded'):
                    continue
                rr = r or {}
                status = {'known': tr('有效'), 'missing': tr('未录入'), 'foreign': tr('其他层已有'), 'excluded': tr('非实测筛除')}[state]
                self.tm_records.insert('', 'end', iid=key, values=(label, w, time_label(rr.get('seconds')), status, tr(rr.get('basis', '—')), ' / '.join(map(tr, tt.layers(s.get('T_tau', {}), key))) or '—', rr.get('note', '')))
        keep = [k for k in self.tm_records.get_children() if k in old]
        self.tm_records.selection_set(keep)
        self.tm_list_info.config(text=f"{tr('显示 ')}{len(self.tm_records.get_children())}{tr(' 条依赖')}")

    def tm_batch(self):
        keys = list(self.tm_records.selection())
        if not keys:
            return messagebox.showinfo(tr('批量赋值'), tr('请先在列表中选中关系（Ctrl/Shift多选）。'), parent=self)
        self.tm_dialog(self.s(), 'T_tau', keys[0], f"{tr('批量赋值：')}{len(keys)}{tr(' 条关系')}", keys=keys)

    def tm_dialog(self, s, field, key, title, keys=None):
        node = field == 'T_node'
        options = tt.NODE_KINDS if node else tt.KINDS
        active = self.tm_node_kind if node else self.tm_kind
        kind = active.get()
        old = {} if keys is not None else tt.get_record(s, field, key, kind) or {}
        w = self.make_dialog(tr('时间记录：') + title, size='760x590', minsize=(480, 390))
        frame = ttk.Frame(w, padding=12)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text=tr('当前时间层：') + tr(kind) + tr('（其他时间层保持不变）'), font=(self.font[0], 12, 'bold'), wraplength=680).pack(anchor='w', pady=(0, 5))
        v = tk.StringVar(value=str(old.get('seconds', '')))
        u = tk.StringVar(value='s')
        basis = tk.StringVar(value=old.get('basis', '专家估计'))
        overwrite = tk.BooleanVar(value=False)
        ttk.Label(frame, text=tr('特征时间 / 正数（原有值以秒显示）')).pack(anchor='w')
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=4)
        ttk.Entry(row, textvariable=v).pack(side='left', fill='x', expand=True)
        ttk.Combobox(row, textvariable=u, values=list(tt.UNITS), state='readonly', width=6).pack(side='left', padx=5)
        ttk.Label(frame, text=tr('数据依据')).pack(anchor='w', pady=(5, 2))
        canonical_combo(frame, basis, tt.BASES).pack(fill='x')
        if keys is not None:
            ttk.Checkbutton(frame, text=tr('覆盖当前层已有记录（默认仅填空白）'), variable=overwrite).pack(anchor='w', pady=5)
        bottom = ttk.Frame(frame)
        bottom.pack(side='bottom', fill='x', pady=5)
        note = self.add_labeled_text(frame, tr('定义、实验条件、参考来源与不确定性'), old.get('note', ''), height=5)

        def commit():
            try:
                r = tt.record(v.get(), u.get(), kind, basis.get(), note.get('1.0', 'end-1c'), node)
                if keys is not None:
                    if not messagebox.askyesno(tr('确认批量赋值'), f"{tr('向 ')}{len(keys)}{tr(' 条选中关系的「')}{tr(kind)}{tr('」层赋相同时间。')}" + (tr('覆盖本层已有记录。') if overwrite.get() else tr('跳过本层已有记录。')) + tr(' 是否继续？'), parent=w):
                        return
                    written, skipped = tt.batch_edges(s, keys, r, overwrite.get())
                else:
                    tt.put_record(s, field, key, r)
            except (ValueError, KeyError, OverflowError) as e:
                return messagebox.showerror(tr('输入错误'), localize_message(str(e)), parent=w)
            w.destroy()
            self.change()
            if keys is not None:
                self.status.set(f"{tr('批量写入 ')}{written}{tr(' 条，跳过 ')}{skipped}{tr(' 条。')}")

        def clear():
            if messagebox.askyesno(tr('清除'), tr('仅清除当前时间层记录（不删除其他层或M依赖）？'), parent=w):
                tt.remove_record(s, field, key, kind)
                w.destroy()
                self.change()
        ttk.Button(bottom, text=tr('保存'), command=commit, style='Accent.TButton').pack(side='right')
        ttk.Button(bottom, text=tr('取消'), command=w.destroy).pack(side='right', padx=5)
        if keys is None:
            ttk.Button(bottom, text=tr('清除本层记录'), command=clear).pack(side='left')

    def tm_csv(self, name, rows):
        path = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', initialfile=name, filetypes=[('CSV', '*.csv')])
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                csv.writer(f).writerows(rows)
            self.status.set(tr('已导出：') + path)
        except OSError as e:
            messagebox.showerror(tr('导出失败'), localize_message(str(e)), parent=self)

    def tm_export(self):
        s, ids, names, _ = self.tm_data()
        rows = [[tr('阶段'), tr('记录类别'), tr('目标/要素ID'), tr('来源ID'), tr('目标/要素'), tr('来源'), 'M', tr('秒'), tr('时间类型'), tr('依据'), tr('备注')]]
        for a in ids:
            for r in tt.layers(s.get('T_node', {}), a).values():
                rows.append([s['name'], tr('状态'), a, '', names[a], '', '', r['seconds'], tr(r['kind']), tr(r['basis']), r.get('note', '')])
            for b in ids:
                if at.weight(s, a, b):
                    for r in tt.layers(s.get('T_tau', {}), m.key(a, b)).values():
                        rows.append([s['name'], tr('关系'), a, b, names[a], names[b], at.weight(s, a, b), r['seconds'], tr(r['kind']), tr(r['basis']), r.get('note', '')])
        self.tm_csv(tr('时间记录.csv'), rows)

    def tm_export_diag(self):
        r = self.tm_current
        if not r:
            return messagebox.showinfo(tr('导出'), tr('请先计算。'), parent=self)
        rows = [[tr('阶段'), self.s()['name']], [tr('时间类型'), tr(r['kind'])], [tr('仅实测'), r['measured']], [tr('窗口秒'), r['window']], ['epsilon_s', r['structure']['epsilon_s']], ['epsilon_tau', r['epsilon_tau']], [tr('覆盖率'), r['coverage']], [tr('可比关系'), r['known_count']], [tr('全部关系'), r['total_count']], [tr('组内时间中位数秒'), r['inside']['median']], [tr('组间时间中位数秒'), r['outside']['median']], [], [tr('目标模块'), tr('来源模块'), tr('时间中位数秒'), tr('可比记录数'), tr('窗口内已知权重'), tr('未纳入权重')]]
        for i in range(len(r['medians'])):
            for j in range(len(r['medians'])):
                rows.append([i + 1, j + 1, r['medians'][i][j], r['sample_counts'][i][j], r['active'][i][j], r['unknown'][i][j]])
        rows.extend([[], [tr('模块'), tr('要素ID'), tr('要素名称')]])
        _, _, names, _ = self.tm_data()
        for i, g in enumerate(r['structure']['groups'], 1):
            rows.extend([[i, x, names[x]] for x in g])
        self.tm_csv(tr('多尺度诊断.csv'), rows)
