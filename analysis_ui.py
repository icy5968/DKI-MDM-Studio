"""V2.2.1 structural analysis workspace; independent of the project schema."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import csv
import analysis_tools as at
import model as m
from i18n import tr, localize_message, canonical_combo, language

def num(x, digits=3):
    return '—' if x is None else f'{x:.{digits}f}'

class AnalysisMixin:

    def build_analysis(self):
        Matrix = self.matrix_cls
        f = self.tabs[tr('结构分析')]
        bar = ttk.Frame(f)
        bar.pack(fill='x', pady=(0, 4))
        self.an_type = tk.StringVar(value=tr('近可分解候选'))
        self.an_a = tk.StringVar(value=tr('全部'))
        self.an_b = tk.StringVar()
        self.an_c = tk.StringVar()
        self.an_k = tk.IntVar(value=3)
        for name in (tr('DSM聚类'), tr('DSM排序'), tr('DMM间接依赖'), tr('近可分解候选')):
            ttk.Radiobutton(bar, text=name, variable=self.an_type, value=name, command=self.refresh_analysis).pack(side='left', padx=4)
        ttk.Button(bar, text=tr('计算 / 更新'), command=self.refresh_analysis, style='Accent.TButton').pack(side='right')
        self.an_params = ttk.Frame(f)
        self.an_params.pack(fill='x', pady=4)
        self.an_fields = []
        self.an_boxes = []
        for var in (self.an_a, self.an_b, self.an_c):
            panel = ttk.Frame(self.an_params)
            label = ttk.Label(panel)
            label.pack(side='left', padx=(0, 4))
            box = ttk.Combobox(panel, textvariable=var, state='readonly', width=20)
            box.pack(side='left')
            box.bind('<<ComboboxSelected>>', lambda e: self.refresh_analysis())
            self.an_fields.append((panel, label))
            self.an_boxes.append(box)
        self.an_k_panel = ttk.Frame(self.an_params)
        ttk.Label(self.an_k_panel, text=tr('聚类数')).pack(side='left', padx=(0, 4))
        sp = ttk.Spinbox(self.an_k_panel, from_=1, to=100, width=4, textvariable=self.an_k, command=self.refresh_analysis)
        sp.pack(side='left')
        self.an_spin = sp
        sp.bind('<Return>', lambda e: self.refresh_analysis())
        ttk.Button(self.an_k_panel, text=tr('自动推荐'), command=self.an_recommend).pack(side='left', padx=5)
        self.an_info = ttk.Label(f, wraplength=1050)
        self.an_info.pack(anchor='w', pady=(2, 5))
        self.an_info.bind('<Configure>', lambda e: None)
        self.an_metrics = ttk.Frame(f)
        self.an_metrics.pack(fill='x', pady=4)
        self.an_metric_vars = []
        for i, name in enumerate((tr('组内依赖占比'), tr('平均组内评分'), tr('平均组间评分'), tr('结构弱耦合 εs'), tr('有向模块度 Qmod'))):
            card = ttk.LabelFrame(self.an_metrics, text=name, padding=(8, 3))
            card.grid(row=0, column=i, sticky='nsew', padx=3)
            self.an_metrics.columnconfigure(i, weight=1)
            var = tk.StringVar(value='—')
            ttk.Label(card, textvariable=var, font=(self.font[0], 16, 'bold')).pack(anchor='w')
            self.an_metric_vars.append(var)
        self.an_nb = ttk.Notebook(f)
        self.an_nb.pack(fill='both', expand=True, pady=(3, 0))
        self.an_views = []
        for name in (tr('重排矩阵'), tr('模块成员'), tr('模块耦合矩阵'), tr('聚类方案比较')):
            tab = ttk.Frame(self.an_nb, padding=4)
            self.an_nb.add(tab, text=name)
            self.an_views.append(tab)
        self.am = Matrix(self.an_views[0], self)
        self.am.pack(fill='both', expand=True)
        t = self.an_views[1]
        ttk.Label(t, text=tr('分组编号仅标识当前方案；模块可以跨越原有领域。')).pack(anchor='w', pady=4)
        self.an_members = self.an_tree(t, [('group', tr('模块'), 110), ('size', tr('模块规模'), 100), ('domain', tr('原所属领域'), 220), ('element', tr('研究要素'), 460)], height=9)
        t = self.an_views[2]
        b = ttk.Frame(t)
        b.pack(fill='x')
        self.an_coup_mode = tk.StringVar(value=tr('平均评分'))
        for label in (tr('平均评分'), tr('总权重')):
            ttk.Radiobutton(b, text=label, value=label, variable=self.an_coup_mode, command=self.an_show_coupling).pack(side='left', padx=5)
        ttk.Label(b, text=tr('行模块依赖列模块；对角线是模块内部依赖。')).pack(side='left', padx=8)
        self.an_coupling = Matrix(t, self)
        self.an_coupling.pack(fill='both', expand=True)
        t = self.an_views[3]
        b = ttk.Frame(t)
        b.pack(fill='x')
        ttk.Button(b, text=tr('比较 2–12 组'), command=self.an_compare).pack(side='left')
        ttk.Button(b, text=tr('应用所选组数'), command=self.an_apply_compare).pack(side='left', padx=5)
        ttk.Button(b, text=tr('导出比较 CSV'), command=self.an_export_compare).pack(side='right')
        self.an_compare_info = ttk.Label(t, text=tr('点击比较，或在参数栏点击自动推荐。'), wraplength=1050)
        self.an_compare_info.pack(anchor='w', pady=5)
        self.an_table = self.an_tree(t, [('k', tr('组数'), 65), ('sizes', tr('模块规模'), 200), ('eta', tr('组内占比'), 100), ('in', tr('组内均值'), 100), ('out', tr('组间均值'), 100), ('eps', 'εs', 90), ('mod', 'Qmod', 90), ('single', tr('单元素组'), 100), ('rec', tr('推荐'), 90)], height=8)
        self.an_table.bind('<Double-1>', lambda e: self.an_apply_compare())
        self.an_results = []
        self.an_rec = None
        self.an_current = None
        self.an_context = None
        ttk.Label(f, text=tr('结构评分为人工定义的 0–3 级依赖；近可分解候选只做静态初筛，不证明物理耦合或时间尺度分离。分析不修改原始项目。'), wraplength=1150).pack(anchor='w', pady=(4, 0))

    def an_tree(self, parent, columns, height=8):
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show='headings', height=height, selectmode='browse')
        for key, label, width in columns:
            tree.heading(key, text=label)
            tree.column(key, width=round((max(width, 600) if language() == "en" and key == "edge" else max(width, 180) if language() == "en" and key in ("element", "name", "domain") else width) * self.dpi_factor), minwidth=40, stretch=True, anchor='w')
        ys = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        xs = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tree.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        return tree

    def an_data(self):
        es = m.elements(self.p)
        scope = self.an_a.get()
        return (self.s(), [e[2] for e in es if scope == tr('全部') or scope == e[1]], {e[2]: e[3] for e in es}, {e[2]: e[1] for e in es})

    def an_key(self):
        s, ids, _, _ = self.an_data()
        return (s['id'], tuple(ids), tuple(sorted(s['M'].items())))

    def an_clear_compare(self):
        self.an_results = []
        self.an_rec = None
        self.an_table.delete(*self.an_table.get_children())
        self.an_compare_info.config(text=tr('当前范围或结构已变化，请重新比较。'))

    def refresh_analysis(self):
        GROUP_COLORS = self.group_colors
        ds = [d['name'] for d in self.p['domains']]
        mode = self.an_type.get()
        dmm = mode == tr('DMM间接依赖')
        cl = mode in (tr('DSM聚类'), tr('近可分解候选'))
        for panel, _ in self.an_fields:
            panel.pack_forget()
        self.an_k_panel.pack_forget()
        for i, ((panel, label), box, var) in enumerate(zip(self.an_fields, self.an_boxes, (self.an_a, self.an_b, self.an_c))):
            opts = ds if dmm or i else [tr('全部')] + ds
            box['values'] = opts
            if var.get() not in opts:
                var.set(opts[min(i, len(opts) - 1)] if opts else '')
            label.config(text=(tr('目标领域'), tr('中间领域'), tr('来源领域'))[i] if dmm else tr('分析范围'))
            if i == 0 or dmm:
                panel.pack(side='left', padx=(0, 10))
        if cl:
            self.an_k_panel.pack(side='left')
        for i, tab in enumerate(self.an_views[1:], 1):
            if cl:
                self.an_nb.add(tab)
            else:
                self.an_nb.hide(tab)
        if not cl:
            self.an_nb.select(self.an_views[0])
            self.an_metrics.pack_forget()
        else:
            self.an_metrics.pack(fill='x', pady=4, before=self.an_nb)
        s, a, names, domains = self.an_data()
        self.an_current = None
        if self.an_context != self.an_key():
            self.an_context = self.an_key()
            self.an_clear_compare()
        if dmm:
            es = m.elements(self.p)
            b = [e[2] for e in es if e[1] == self.an_b.get()]
            c = [e[2] for e in es if e[1] == self.an_c.get()]
            vals = at.indirect(s, a, b, c)
            self.an_info.config(text=f"{tr('分析路径：')}{self.an_c.get()} → {self.an_b.get()} → {self.an_a.get()}{tr('；二步路径权重之和，行目标、列来源。')}")
            self.am.show(tr('二步依赖'), [(x, names[x]) for x in a], [(x, names[x]) for x in c], lambda x, y: vals.get((x, y)), scale=max([1] + list(vals.values())), hint=tr('DMM(目标,中间) × DMM(中间,来源)'))
            return
        if not a:
            self.an_info.config(text=tr('暂无要素。'))
            self.am.show(mode, [], [], lambda x, y: 0)
            self.an_members.delete(*self.an_members.get_children())
            self.an_coupling.show(tr('模块耦合'), [], [], lambda x, y: None)
            for var in self.an_metric_vars:
                var.set('—')
            return
        if not cl:
            groups = at.sequence(s, a)
            self.an_info.config(text=f"{tr('强连通分量 + 拓扑排序：')}{len(groups)}{tr(' 个顺序块，')}{sum((len(g) > 1 for g in groups))}{tr(' 个多要素反馈块。')}")
            grp = {x: i + 1 for i, g in enumerate(groups) for x in g}
            order = [(x, f'[{grp[x]}] {names[x]}') for g in groups for x in g]
            self.am.show(mode, order, order, lambda x, y: None if x == y else at.weight(s, x, y), highlight=lambda x, y: 'diag' if x == y else '', hint=tr('方括号为顺序块编号'), groups=groups)
            return
        try:
            k = max(1, min(len(a), self.an_k.get()))
        except (tk.TclError, ValueError):
            k = min(3, len(a))
        self.an_k.set(k)
        self.an_spin.configure(to=max(1, len(a)))
        r = at.near_decomp(s, a, k)
        self.an_current = r
        groups = r['groups']
        grp = {x: i + 1 for i, g in enumerate(groups) for x in g}
        order = [(x, f'[{grp[x]}] {names[x]}') for g in groups for x in g]
        vals = ['—' if r['inside_ratio'] is None else f"{r['inside_ratio']:.1%}", num(r['avg_in']), num(r['avg_out']), num(r['epsilon_s']), num(r['modularity'])]
        for var, v in zip(self.an_metric_vars, vals):
            var.set(v)
        self.an_info.config(text=f"{len(a)}{tr(' 个要素 → ')}{len(groups)}{tr(' 组（规模：')}" + ' / '.join(map(str, r['sizes'])) + f"{tr('）；组内权重 ')}{r['inside']}/{r['total']}{tr('；跨组权重 ')}{r['outside']}{tr('。')}" + (tr(' 无依赖，分组仅为形式结果。') if not r['total'] else '') + (tr(' εs 不适用：缺少有效组内或组间比较。') if r['epsilon_s'] is None else ''))
        self.am.show(mode, order, order, lambda x, y: None if x == y else at.weight(s, x, y), highlight=lambda x, y: 'diag' if x == y else '', hint=tr('彩色边框标识模块；颜色不改变依赖等级'), groups=groups)
        self.an_members.delete(*self.an_members.get_children())
        for i, g in enumerate(groups, 1):
            tag = f'g{i}'
            self.an_members.tag_configure(tag, foreground=GROUP_COLORS[(i - 1) % len(GROUP_COLORS)])
            for x in g:
                self.an_members.insert('', 'end', values=(f"{tr('模块 ')}{i}", len(g), domains[x], names[x]), tags=(tag,))
        self.an_show_coupling()

    def an_show_coupling(self):
        r = self.an_current
        if not r:
            return
        mean = self.an_coup_mode.get() == tr('平均评分')
        v = r['means'] if mean else r['sums']
        groups = r['groups']
        rows = [(i, f"{tr('模块 ')}{i + 1}{tr('（')}{len(g)}{tr('项）')}") for i, g in enumerate(groups)]
        scale = 3 if mean else max([1] + [x for row in v for x in row])
        self.an_coupling.show(tr('模块平均依赖') if mean else tr('模块总权重'), rows, rows, lambda i, j: v[i][j], scale=scale, kind='decimal' if mean else 'normal', hint=tr('行依赖列；— 表示无可能连接（如单元素组内部）') if mean else tr('行依赖列；总权重含所有有向依赖'), groups=[[i] for i in range(len(groups))])

    def an_compare(self):
        s, a, _, _ = self.an_data()
        if len(a) > 200:
            messagebox.showinfo(tr('方案比较'), tr('当前自动比较限定为200个要素以内；请选择较小分析范围。'), parent=self)
            return False
        self.an_context = self.an_key()
        self.status.set(tr('正在比较聚类方案…'))
        self.update_idletasks()
        self.an_results, self.an_rec = at.compare_partitions(s, a)
        self.an_table.delete(*self.an_table.get_children())
        for r in self.an_results:
            k = len(r['groups'])
            self.an_table.insert('', 'end', iid=str(k), values=(k, ' / '.join(map(str, r['sizes'])), '—' if r['inside_ratio'] is None else f"{r['inside_ratio']:.1%}", num(r['avg_in']), num(r['avg_out']), num(r['epsilon_s']), num(r['modularity']), r['singletons'], tr('建议') if r is self.an_rec else ''))
        self.an_compare_info.config(text=(tr('建议 ') + str(len(self.an_rec['groups'])) + tr(' 组：在至少两个非单元素模块且 Qmod>0 的候选中最大化 Qmod。') if self.an_rec else tr('未找到满足推荐条件的划分（或要素/依赖不足）；请结合领域含义手动选择。')) + tr(' 搜索范围 2–min(12,n−1)，仅比较平均链接层次树的切分，并非全局最优。'))
        self.an_nb.select(self.an_views[3])
        self.status.set(tr('聚类方案比较完成'))
        return True

    def an_recommend(self):
        if not self.an_compare():
            return
        if self.an_rec:
            k = len(self.an_rec['groups'])
            self.an_k.set(k)
            self.refresh_analysis()
            self.an_table.selection_set(str(k))
            self.an_table.see(str(k))
            self.an_nb.select(self.an_views[3])

    def an_apply_compare(self):
        selected = self.an_table.selection()
        if not selected:
            return
        self.an_k.set(int(selected[0]))
        self.refresh_analysis()
        self.an_nb.select(self.an_views[0])

    def an_export_compare(self):
        if not self.an_results:
            return messagebox.showinfo(tr('导出'), tr('请先比较聚类方案。'), parent=self)
        path = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', filetypes=[('CSV', '*.csv')], initialfile=tr('聚类方案比较.csv'))
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.writer(f)
                w.writerow([tr('组数'), tr('模块规模'), tr('组内权重'), tr('组间权重'), tr('组内占比'), tr('组内均值'), tr('组间均值'), 'epsilon_s', 'Qmod', tr('单元素组'), tr('推荐')])
                for r in self.an_results:
                    w.writerow([len(r['groups']), ';'.join(map(str, r['sizes'])), r['inside'], r['outside'], r['inside_ratio'], r['avg_in'], r['avg_out'], r['epsilon_s'], r['modularity'], r['singletons'], r is self.an_rec])
            self.status.set(tr('已导出：') + path)
        except OSError as e:
            messagebox.showerror(tr('导出失败'), localize_message(str(e)), parent=self)
