"""DKI-MDM Studio V2.3.2 — native Tk desktop GUI, no browser/server."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog, font as tkfont
import csv, json, copy, html, os, sys, traceback, math
from pathlib import Path
import model as m
import analysis_tools as at
from analysis_ui import AnalysisMixin
from time_ui import TimeMixin
from i18n import tr, localize_message, language, set_language, example_path, localized_blank, load_preference

def enable_dpi():
    if sys.platform == 'win32':
        import ctypes
        try:
            result = ctypes.windll.shcore.SetProcessDpiAwareness(1)
            if result == 0 or result == -2147024891:
                return
        except (AttributeError, OSError):
            pass
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
enable_dpi()
ROOT = Path(__file__).resolve().parent
BG = '#f2f5f8'
INK = '#193144'
TEAL = '#087e82'
GOLD = '#ba7418'
WHITE = '#ffffff'
GREY = '#e8edf2'
GROUP_COLORS = ['#176b87', '#9b5716', '#69499b', '#28784c', '#a23d5b', '#5265a1', '#716327', '#52616b']

def short(s, n=16):
    return s if len(s) <= n else s[:n - 1] + '…'

def fmt(v):
    return '—' if v is None else f'{v:g}' if isinstance(v, (int, float)) else str(v)

def blend(a, b, f):
    f = max(0, min(1, f))
    return '#' + ''.join((f'{round(int(a[i:i + 2], 16) * (1 - f) + int(b[i:i + 2], 16) * f):02x}' for i in (1, 3, 5)))

def atomic_save(p, path):
    m.validate(p)
    path = Path(path)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)

class Matrix(ttk.Frame):
    """Native vector drawing; four synchronized canvases keep headers frozen."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.rows = []
        self.cols = []
        self.cells = []
        self.edit = None
        self.title = tr('矩阵')
        self.kind = 'normal'
        self.selected = None
        self.job = None
        self.anchor = None
        self.group_ranges = []
        self.group_index = {}
        self.mode = tk.StringVar(value=tr('适应窗口'))
        self.zoom = tk.IntVar(value=100)
        self.size = tk.IntVar(value=12)
        self.base_w = tk.IntVar(value=155 if language() == 'en' else 118)
        self.base_h = tk.IntVar(value=52 if language() == 'en' else 38)
        self.base_l = tk.IntVar(value=390 if language() == 'en' else 320)
        self.png_scale = tk.IntVar(value=2)
        self.auto_font = tk.BooleanVar(value=True)
        top = ttk.Frame(self)
        top.pack(fill='x', pady=(0, 4))
        self.info = ttk.Label(top, text='', foreground='#516777')
        self.info.pack(side='left', fill='x', expand=True)
        for name, typ in [(tr('导出 CSV'), 'csv'), ('SVG', 'svg'), ('PNG', 'png')]:
            ttk.Button(top, text=name, command=lambda t=typ: self.export(t)).pack(side='right', padx=2)
        controls = ttk.Frame(self)
        controls.pack(fill='x', pady=(0, 5))

        def control(label, var, lo, hi, step=1, w=5, cb=None, parent=None):
            parent = parent or controls
            ttk.Label(parent, text=label).pack(side='left', padx=(8, 2))
            sp = ttk.Spinbox(parent, from_=lo, to=hi, increment=step, textvariable=var, width=w, command=cb or self.schedule)
            sp.pack(side='left')
            sp.bind('<Return>', lambda e: (cb or self.schedule)())
            sp.bind('<FocusOut>', lambda e: (cb or self.schedule)())
            return sp
        ttk.Label(controls, text=tr('显示')).pack(side='left')
        c = ttk.Combobox(controls, textvariable=self.mode, values=[tr('适应宽度'), tr('适应窗口'), tr('手动缩放')], state='readonly', width=13 if language() == 'en' else 10)
        c.pack(side='left', padx=3)
        c.bind('<<ComboboxSelected>>', lambda e: self.schedule())
        ttk.Button(controls, text='−', width=3, command=lambda: self.step_zoom(-10)).pack(side='left', padx=(4, 0))
        control(tr('缩放%'), self.zoom, 25, 400, 5, 5, self.manual_zoom)
        ttk.Button(controls, text='+', width=3, command=lambda: self.step_zoom(10)).pack(side='left', padx=2)
        ttk.Checkbutton(controls, text=tr('字号随缩放'), variable=self.auto_font, command=self.schedule).pack(side='left', padx=8)
        ttk.Button(controls, text=tr('重置视图'), command=self.reset).pack(side='left', padx=4)
        ttk.Label(controls, text=tr('PNG倍率')).pack(side='right')
        ttk.Spinbox(controls, from_=1, to=4, textvariable=self.png_scale, width=3).pack(side='right', padx=4)
        controls2 = ttk.Frame(self)
        controls2.pack(fill='x', pady=(0, 6))
        control(tr('字号 pt'), self.size, 7, 40, parent=controls2)
        control(tr('列宽'), self.base_w, 42, 360, 5, parent=controls2)
        control(tr('行高'), self.base_h, 22, 220, 5, parent=controls2)
        control(tr('行标题宽'), self.base_l, 120, 680, 10, parent=controls2)
        ttk.Label(controls2, text=tr('Ctrl+滚轮缩放 · 拖动表头调整 · Ctrl+C复制')).pack(side='left', padx=8)
        self.frame = ttk.Frame(self)
        self.frame.pack(fill='both', expand=True)
        f = self.frame

        def canvas():
            return tk.Canvas(f, bg=WHITE, highlightthickness=0, borderwidth=0)
        self.corner = canvas()
        self.top = canvas()
        self.left = canvas()
        self.cv = canvas()
        self.corner.grid(row=0, column=0, sticky='nsew')
        self.top.grid(row=0, column=1, sticky='nsew')
        self.left.grid(row=1, column=0, sticky='nsew')
        self.cv.grid(row=1, column=1, sticky='nsew')
        f.rowconfigure(1, weight=1)
        f.columnconfigure(1, weight=1)
        self.vs = ttk.Scrollbar(f, orient='vertical', command=self.yview)
        self.hs = ttk.Scrollbar(f, orient='horizontal', command=self.xview)
        self.vs.grid(row=1, column=2, sticky='ns')
        self.hs.grid(row=2, column=1, sticky='ew')
        self.cv.configure(xscrollcommand=self.xsync, yscrollcommand=self.ysync)
        self.cv.bind('<Button-1>', self.click)
        self.cv.bind('<B1-Motion>', self.drag_select)
        self.cv.bind('<Double-Button-1>', self.dbl)
        self.cv.bind('<Control-c>', self.copy_selection)
        self.cv.bind('<Control-C>', self.copy_selection)
        for cv in (self.cv, self.top, self.left, self.corner):
            cv.bind('<MouseWheel>', lambda e: self.wheel(e))
            cv.bind('<Button-4>', lambda e: self.wheel(e, 1))
            cv.bind('<Button-5>', lambda e: self.wheel(e, -1))
            cv.bind('<Shift-MouseWheel>', lambda e: self.wheel(e, horizontal=True))
            cv.bind('<Control-MouseWheel>', lambda e: self.wheel(e, zoom=True))
            cv.bind('<Control-Button-4>', lambda e: self.wheel(e, 1, zoom=True))
            cv.bind('<Control-Button-5>', lambda e: self.wheel(e, -1, zoom=True))
        for cv, axis in ((self.top, 'w'), (self.left, 'h'), (self.corner, 'l')):
            cv.bind('<ButtonPress-1>', lambda e, a=axis: self.resize_start(e, a))
            cv.bind('<B1-Motion>', lambda e, a=axis: self.resize_move(e, a))
            cv.bind('<ButtonRelease-1>', lambda e, a=axis: self.resize_end(e, a))
            cv.configure(cursor='sb_v_double_arrow' if axis == 'h' else 'sb_h_double_arrow')
        self.frame.bind('<Configure>', lambda e: self.schedule())
        self.lw = 320
        self.cw = 118
        self.rh = 38
        self.hh = 60
        self.fontpx = 16
        self.factor = 1.0
        self._resize = None

    def integer(self, var, lo, hi, default):
        try:
            return max(lo, min(hi, int(var.get())))
        except (tk.TclError, ValueError):
            return default

    def reset(self):
        for var, v in [(self.zoom, 100), (self.size, 12), (self.base_w, 155 if language() == 'en' else 118), (self.base_h, 52 if language() == 'en' else 38), (self.base_l, 390 if language() == 'en' else 320), (self.mode, tr('适应窗口')), (self.auto_font, True)]:
            var.set(v)
        self.schedule()

    def manual_zoom(self):
        self.mode.set(tr('手动缩放'))
        self.schedule()

    def step_zoom(self, d):
        current = round(self.factor / max(self.app.dpi_factor, 0.1) * 100) if self.mode.get() != tr('手动缩放') else self.integer(self.zoom, 25, 400, 100)
        self.zoom.set(max(25, min(400, current + d)))
        self.manual_zoom()

    def wheel(self, e, d=None, horizontal=False, zoom=False):
        d = d if d is not None else 1 if e.delta > 0 else -1
        if zoom:
            self.step_zoom(d * 10)
        elif horizontal:
            self.xview('scroll', -d * max(24, self.cw // 2), 'units')
        else:
            self.yview('scroll', -d * max(24, self.rh // 2), 'units')
        return 'break'

    def xview(self, *args):
        self.cv.xview(*args)
        self.top.xview_moveto(self.cv.xview()[0])

    def yview(self, *args):
        self.cv.yview(*args)
        self.left.yview_moveto(self.cv.yview()[0])

    def xsync(self, a, b):
        self.hs.set(a, b)
        self.top.xview_moveto(float(a))

    def ysync(self, a, b):
        self.vs.set(a, b)
        self.left.yview_moveto(float(a))

    def schedule(self):
        if self.job is not None:
            self.after_cancel(self.job)
        self.job = self.after(70, self.draw)

    def resize_start(self, e, a):
        pos = e.x_root if a != 'h' else e.y_root
        dim = {'w': self.cw, 'h': self.rh, 'l': self.lw}[a]
        self._resize = (a, pos, dim, self.factor)
        self.zoom.set(max(25, min(400, round(self.factor / max(self.app.dpi_factor, 0.1) * 100))))
        self.mode.set(tr('手动缩放'))

    def resize_move(self, e, a):
        if not self._resize:
            return
        _, pos, dim, factor = self._resize
        current = e.x_root if a != 'h' else e.y_root
        var, lo, hi = {'w': (self.base_w, 42, 360), 'h': (self.base_h, 22, 220), 'l': (self.base_l, 120, 680)}[a]
        var.set(max(lo, min(hi, round((dim + current - pos) / max(0.1, factor)))))
        self.schedule()

    def resize_end(self, e, a):
        self.resize_move(e, a)
        self._resize = None

    def show(self, title, rows, cols, value, scale=3, kind='normal', edit=None, hint='', highlight=None, groups=None):
        self.title = title
        self.rows = rows
        self.cols = cols
        self.edit = edit
        self.kind = kind
        self.cells = []
        self.selected = None
        self.anchor = None
        self.group_ranges = []
        self.group_index = {}
        pos = 0
        for gi, g in enumerate(groups or []):
            self.group_ranges.append((pos, pos + len(g), GROUP_COLORS[gi % len(GROUP_COLORS)]))
            self.group_index.update({x: gi for x in g})
            pos += len(g)
        for ri, (rk, rn) in enumerate(rows):
            rr = []
            for ci, (ck, cn) in enumerate(cols):
                v = value(rk, ck)
                num = v if isinstance(v, (float, int)) else 0
                col = blend(WHITE, GOLD if kind in ('K', 'Q', 'B') else TEAL, min(1, num / max(scale, 0.001)) * 0.85) if v is not None else '#edf0f4'
                txt = fmt(v)
                if kind == 'pct' and v is not None:
                    txt = f'{v:.0%}'
                if kind == 'decimal' and v is not None:
                    txt = f'{v:.3f}'
                if kind == 'time' and v is not None:
                    from time_ui import time_label
                    txt = time_label(v)
                    col = blend(WHITE, TEAL, max(0.12, min(0.9, (math.log10(v) + 3) / 9)))
                if highlight:
                    special = highlight(rk, ck)
                    if special == 'star':
                        col = '#e1a548'
                        txt += '*'
                    elif special == 'diag':
                        col = '#dbe4ed'
                    elif special == 'off':
                        col = '#f0f3f6'
                    elif special == 'missing':
                        col = '#fff0c9'
                        txt = tr('待填')
                    elif special == 'foreign':
                        col = '#e5e1f5'
                        txt = tr('其他层')
                    elif special == 'excluded':
                        col = '#f6ddd3'
                        txt = tr('已筛除')
                rgb = [int(col[i:i + 2], 16) / 255 for i in (1, 3, 5)]
                lum = sum((w * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for w, v in zip((0.2126, 0.7152, 0.0722), rgb)))
                fg = WHITE if lum < 0.29 else '#152b3b'
                rr.append((txt, col, fg, v))
            self.cells.append(rr)
        self.info.config(text=f'{len(rows)} × {len(cols)}  |  ' + hint)
        self.draw()

    def geometry(self):
        return (self.lw + len(self.cols) * self.cw, self.hh + len(self.rows) * self.rh)

    def primitives(self):
        yield (0, 0, self.lw, self.hh, '#e2eaf0', self.title, INK)
        for c, (key, name) in enumerate(self.cols):
            yield (self.lw + c * self.cw, 0, self.cw, self.hh, self.header_color(key), name, INK)
        for r, (key, name) in enumerate(self.rows):
            y = self.hh + r * self.rh
            yield (0, y, self.lw, self.rh, self.header_color(key), name, INK)
            for c, (txt, col, fg, _) in enumerate(self.cells[r]):
                yield (self.lw + c * self.cw, y, self.cw, self.rh, col, txt, fg)

    def header_color(self, key):
        gi = self.group_index.get(key)
        return '#e2eaf0' if gi is None else blend(WHITE, GROUP_COLORS[gi % len(GROUP_COLORS)], 0.18)

    def block_rects(self):
        for a, b, color in self.group_ranges:
            yield (self.lw + a * self.cw + 1, self.hh + a * self.rh + 1, self.lw + b * self.cw - 1, self.hh + b * self.rh - 1, color)

    def lines(self, txt, w, h):
        maxlines = max(1, (h - 6) // max(1, self.lineheight))
        width = max(8, w - 10)
        out = []
        line = ''
        for ch in str(txt):
            if ch == '\n' or self.drawfont.measure(line + ch) > width:
                if line:
                    out.append(line)
                line = '' if ch == '\n' else ch
            else:
                line += ch
        if line or not out:
            out.append(line)
        if len(out) > maxlines:
            out = out[:maxlines]
            last = out[-1]
            while last and self.drawfont.measure(last + '…') > width:
                last = last[:-1]
            out[-1] = last + '…'
        return out

    def draw(self):
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        dpi = self.app.dpi_factor
        bw = self.integer(self.base_w, 42, 360, 118)
        bh = self.integer(self.base_h, 22, 220, 38)
        bl = self.integer(self.base_l, 120, 680, 320)
        mode = self.mode.get()
        z = self.integer(self.zoom, 25, 400, 100) / 100
        availw = max(1, self.frame.winfo_width() - int(20 * dpi))
        availh = max(1, self.frame.winfo_height() - int(20 * dpi))
        fit = availw / max(1, bl + len(self.cols) * bw) / dpi
        if mode != tr('手动缩放') and availw > 100:
            z = max(0.25, min(4, fit))
        self.factor = dpi * z
        f = self.factor
        self.lw = max(60, round(bl * f))
        self.cw = max(14, round(bw * f))
        self.rh = max(12, round(bh * f))
        self.fontpx = max(7, round(self.integer(self.size, 7, 40, 12) * dpi * 96 / 72 * (z if self.auto_font.get() else 1)))
        self.drawfont = tkfont.Font(root=self, font=(self.app.font[0], -self.fontpx))
        self.lineheight = self.drawfont.metrics('linespace')
        self.hh = max(round(60 * f), self.lineheight * (3 if language() == 'en' else 2) + 8)
        self.rh = max(self.rh, self.lineheight + 6)
        if mode == tr('适应窗口') and self.rows and (availh > 100):
            self.rh = max(self.rh, int((availh - self.hh) / len(self.rows)))
        if mode != tr('手动缩放'):
            self.zoom.set(round(z * 100))
        if availw > 100:
            self.lw = min(self.lw, max(60, int(availw * 0.62)))
        if availh > 100:
            self.hh = min(self.hh, max(30, int(availh * 0.45)))
        oldx = self.cv.xview()[0]
        oldy = self.cv.yview()[0]
        bodyw = max(1, len(self.cols) * self.cw)
        bodyh = max(1, len(self.rows) * self.rh)
        self.corner.configure(width=self.lw, height=self.hh)
        self.top.configure(height=self.hh, width=1, scrollregion=(0, 0, bodyw, self.hh))
        self.left.configure(width=self.lw, height=1, scrollregion=(0, 0, self.lw, bodyh))
        self.cv.configure(width=1, height=1, scrollregion=(0, 0, bodyw, bodyh), xscrollincrement=1, yscrollincrement=1)
        for cv in (self.corner, self.top, self.left, self.cv):
            cv.delete('all')
        for x, y, w, h, col, txt, fg in self.primitives():
            if x == 0 and y == 0:
                cv = self.corner
            elif y == 0:
                cv = self.top
                x -= self.lw
            elif x == 0:
                cv = self.left
                y -= self.hh
            else:
                cv = self.cv
                x -= self.lw
                y -= self.hh
            cv.create_rectangle(x, y, x + w, y + h, fill=col, outline='#cdd9e2')
            cv.create_text(x + w / 2, y + h / 2, text='\n'.join(self.lines(txt, w, h)), fill=fg, font=self.drawfont, justify='center')
        for x1, y1, x2, y2, color in self.block_rects():
            self.cv.create_rectangle(x1 - self.lw, y1 - self.hh, x2 - self.lw, y2 - self.hh, outline=color, width=max(2, round(2 * self.app.dpi_factor)), tags='module_border')
        if not self.rows or not self.cols:
            self.cv.create_text(12, 20, anchor='nw', text=tr('暂无数据，请先添加领域、人员或知识接口。'), fill=INK, font=self.app.font)
        self.cv.xview_moveto(oldx)
        self.cv.yview_moveto(oldy)
        self.top.xview_moveto(self.cv.xview()[0])
        self.left.yview_moveto(self.cv.yview()[0])
        self.paint_selection()

    def locate(self, e):
        c = int(self.cv.canvasx(e.x) // self.cw)
        r = int(self.cv.canvasy(e.y) // self.rh)
        return (r, c) if 0 <= r < len(self.rows) and 0 <= c < len(self.cols) else None

    def paint_selection(self):
        self.cv.delete('selection')
        if self.selected:
            a, b, c, d = self.selected
            self.cv.create_rectangle(b * self.cw + 1, a * self.rh + 1, (d + 1) * self.cw - 1, (c + 1) * self.rh - 1, outline='#153b70', width=2, tags='selection')

    def click(self, e):
        rc = self.locate(e)
        self.cv.focus_set()
        if rc:
            r, c = rc
            self.anchor = rc
            self.selected = (r, c, r, c)
            self.paint_selection()
            self.app.status.set(f'{self.rows[r][1]} × {self.cols[c][1]} = {self.cells[r][c][0]}')

    def drag_select(self, e):
        rc = self.locate(e)
        if rc and self.anchor:
            a, b = self.anchor
            r, c = rc
            self.selected = (min(a, r), min(b, c), max(a, r), max(b, c))
            self.paint_selection()

    def copy_selection(self, e=None):
        if self.selected:
            a, b, c, d = self.selected
            self.clipboard_clear()
            self.clipboard_append('\n'.join(('\t'.join((self.cells[r][k][0] for k in range(b, d + 1))) for r in range(a, c + 1))))
            self.app.status.set(tr('已复制矩阵选区（制表符分隔）'))
        return 'break'

    def dbl(self, e):
        rc = self.locate(e)
        if rc and self.edit:
            r, c = rc
            try:
                self.edit(self.rows[r][0], self.cols[c][0], self.cells[r][c][3])
            except Exception as ex:
                messagebox.showerror(tr('无法编辑'), localize_message(str(ex)), parent=self.app)

    def export(self, typ):
        path = filedialog.asksaveasfilename(parent=self.app, defaultextension='.' + typ, filetypes=[(typ.upper(), '*.' + typ)], initialfile=self.title.replace('/', '_') + '.' + typ)
        if not path:
            return
        try:
            if typ == 'csv':
                with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                    wr = csv.writer(f)
                    wr.writerow([self.title] + [n for _, n in self.cols])
                    wr.writerows([[n] + [fmt(c[3]) if self.kind != 'pct' else '' if c[3] is None else f'{c[3]:.4f}' for c in self.cells[i]] for i, (_, n) in enumerate(self.rows)])
            elif typ == 'svg':
                w, h = self.geometry()
                out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="white"/>']
                for x, y, wc, hc, col, txt, fg in self.primitives():
                    out.append(f'<rect x="{x}" y="{y}" width="{wc}" height="{hc}" fill="{col}" stroke="#cdd9e2"/>')
                    lines = self.lines(txt, wc, hc)
                    for i, line in enumerate(lines):
                        out.append(f'<text x="{x + wc / 2}" y="{y + hc / 2 + (i - (len(lines) - 1) / 2) * self.lineheight}" dominant-baseline="central" text-anchor="middle" font-family="Microsoft YaHei,Noto Sans CJK SC,sans-serif" font-size="{self.fontpx}" fill="{fg}">{html.escape(line)}</text>')
                for x1, y1, x2, y2, color in self.block_rects():
                    out.append(f'<rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" fill="none" stroke="{color}" stroke-width="2"/>')
                Path(path).write_text(''.join(out) + '</svg>', encoding='utf-8')
            else:
                from PIL import Image, ImageDraw, ImageFont
                w, h = self.geometry()
                s = self.integer(self.png_scale, 1, 4, 2)
                if (w + 1) * (h + 1) * s * s > 80000000:
                    raise ValueError(tr('图片超过8000万像素，请降低PNG倍率或筛选矩阵。'))
                candidates = [Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/msyh.ttc', Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'), Path('/System/Library/Fonts/PingFang.ttc')]
                fontpath = next((x for x in candidates if x.exists()), None)
                if not fontpath:
                    raise ValueError(tr('未找到中文字体，请使用SVG导出。'))
                img = Image.new('RGB', ((w + 1) * s, (h + 1) * s), 'white')
                draw = ImageDraw.Draw(img)
                font = ImageFont.truetype(str(fontpath), self.fontpx * s)
                for x, y, wc, hc, col, txt, fg in self.primitives():
                    draw.rectangle((x * s, y * s, (x + wc) * s, (y + hc) * s), fill=col, outline='#cdd9e2', width=s)
                    lines = self.lines(txt, wc, hc)
                    for i, line in enumerate(lines):
                        draw.text(((x + wc / 2) * s, (y + hc / 2 + (i - (len(lines) - 1) / 2) * self.lineheight) * s), line, font=font, fill=fg, anchor='mm')
                for x1, y1, x2, y2, color in self.block_rects():
                    draw.rectangle((x1 * s, y1 * s, x2 * s, y2 * s), outline=color, width=2 * s)
                img.save(path, dpi=(96 * s, 96 * s))
            self.app.status.set(tr('已导出：') + path)
        except ImportError:
            messagebox.showinfo(tr('PNG导出'), tr('请运行 python -m pip install pillow；CSV与SVG无需第三方库。'), parent=self.app)
        except Exception as ex:
            messagebox.showerror(tr('导出失败'), localize_message(str(ex)), parent=self.app)

class App(tk.Tk, AnalysisMixin, TimeMixin):
    matrix_cls = Matrix
    group_colors = GROUP_COLORS

    def __init__(self, p=None):
        super().__init__()
        self.dpi_factor = max(0.75, min(4.0, self.winfo_fpixels('1i') / 96))
        self.title(tr('DKI-MDM Studio 2.3.1 | 知识与能力管理').replace('2.3.1','2.3.2'))
        self.geometry(f'{min(self.winfo_screenwidth() - 50, round(1440 * self.dpi_factor))}x{min(self.winfo_screenheight() - 100, round(900 * self.dpi_factor))}')
        self.minsize(850, 550)
        self.configure(bg=BG)
        self.font = ('Segoe UI' if language() == 'en' and sys.platform == 'win32' else 'Microsoft YaHei UI' if sys.platform == 'win32' else 'PingFang SC' if sys.platform == 'darwin' else 'Noto Sans CJK SC', 11)
        self.option_add('*Font', self.font)
        self.p = p or m.migrate(json.loads(example_path(ROOT, 'example_endovascular_v2.json').read_text(encoding='utf-8')))
        self.path = None
        self.dirty = False
        self.status = tk.StringVar(value=tr('就绪'))
        self.preview = None
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('.', font=self.font)
        style.configure('TNotebook.Tab', font=self.font)
        style.configure('TButton', font=self.font)
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=INK)
        style.configure('TButton', padding=(9, 5))
        style.configure('TNotebook', background=BG)
        style.configure('TNotebook.Tab', padding=(5 if language() == 'en' else 13, 8))
        style.configure('Treeview', rowheight=round(31 * self.dpi_factor))
        style.configure('Treeview.Heading', font=(self.font[0], 11, 'bold'))
        style.configure('Accent.TButton', background=TEAL, foreground='white')
        style.map('Accent.TButton', background=[('active', '#096970')])
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Control-s>', lambda e: self.save())
        self.bind('<Control-o>', lambda e: self.open())
        self.make_menu()
        head = tk.Frame(self, bg='#183548', height=68)
        head.pack(fill='x')
        self.lang_box = ttk.Combobox(head, values=('简体中文', 'English'), state='readonly', width=12)
        self.lang_box.current(1 if language() == 'en' else 0)
        self.lang_box.pack(side='right', padx=12)
        self.lang_box.bind('<<ComboboxSelected>>', self.switch_language)
        tk.Label(head, text='DKI-MDM  /  STUDIO 2.3.2', bg='#183548', fg='white', font=(self.font[0], 16, 'bold')).pack(side='left', padx=20, pady=17)
        tk.Label(head, text=tr('知识接口 · 人员能力 · 科研资源'), bg='#183548', fg='#b8d5dd', font=self.font).pack(side='right', padx=20)
        bar = ttk.Frame(self, padding=(12, 8))
        bar.pack(fill='x')
        self.project_label = ttk.Label(bar, font=(self.font[0], 12, 'bold'))
        self.project_label.pack(side='left', expand=True, fill='x')
        ttk.Button(bar, text=tr('项目名称'), command=self.rename_project).pack(side='left', padx=3)
        ttk.Button(bar, text=tr('打开'), command=self.open).pack(side='left', padx=3)
        ttk.Button(bar, text=tr('保存'), command=self.save, style='Accent.TButton').pack(side='left', padx=3)
        ttk.Label(bar, text=tr('研究阶段：')).pack(side='left', padx=(12, 2))
        self.stage_combo = ttk.Combobox(bar, state='readonly', width=25)
        self.stage_combo.pack(side='left')
        self.stage_combo.bind('<<ComboboxSelected>>', self.switch_stage)
        ttk.Button(bar, text=tr('阶段管理'), command=self.manage_stage).pack(side='left', padx=4)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill='both', expand=True, padx=12, pady=(0, 8))
        self.tabs = {}
        for title in [tr('总览 MDM'), tr('领域与人员'), tr('结构 M / 知识 K'), tr('人员能力 H'), tr('接口需求 Q / 转译资格 B'), tr('能力匹配 C'), tr('人员优化 / 缺口'), tr('资源配置 R'), tr('结构分析'), tr('多尺度分析')]:
            f = ttk.Frame(self.nb, padding=10)
            self.nb.add(f, text=title)
            self.tabs[title] = f
        self.build_overview()
        self.build_entities()
        self.build_mk()
        self.build_h()
        self.build_qb()
        self.build_c()
        self.build_plan()
        self.build_r()
        self.build_analysis()
        self.build_time()
        ttk.Label(self, textvariable=self.status, anchor='w', padding=(12, 5)).pack(fill='x')
        self.refresh()
        self.nb.bind('<<NotebookTabChanged>>', lambda e: self.refresh_current())

    def switch_language(self, event=None):
        target = 'en' if self.lang_box.current() == 1 else 'zh'
        if target == language():
            return
        self.switch_state = (target, self.p, self.path, self.dirty, self.nb.index('current'), self.geometry(), self.preview)
        self.destroy()

    def make_menu(self):
        menu = tk.Menu(self)
        f = tk.Menu(menu, tearoff=0)
        f.add_command(label=tr('新建项目'), command=self.new)
        f.add_command(label=tr('打开 JSON…'), command=self.open, accelerator='Ctrl+O')
        f.add_command(label=tr('保存'), command=self.save, accelerator='Ctrl+S')
        f.add_command(label=tr('另存为…'), command=lambda: self.save(True))
        f.add_separator()
        f.add_command(label=tr('载入介入式 V2 示例'), command=lambda: self.load_example('example_endovascular_v2.json'))
        f.add_command(label=tr('载入多尺度演示（假设数据）'), command=lambda: self.load_example('example_multiscale_v23.json'))
        f.add_command(label=tr('载入多时间层演示（假设数据）'), command=lambda: self.load_example('example_multilayer_v231.json'))
        f.add_command(label=tr('载入非侵入式 V1 示例'), command=lambda: self.load_example('example_noninvasive_v1.json'))
        f.add_separator()
        f.add_command(label=tr('退出'), command=self.close)
        menu.add_cascade(label=tr('文件'), menu=f)
        h = tk.Menu(menu, tearoff=0)
        h.add_command(label=tr('能力等级 L0—L5'), command=lambda: messagebox.showinfo(tr('能力等级'), '\n'.join(map(tr, m.LEVELS)) + tr('\n— 代表尚未评估，而非L0。'), parent=self))
        h.add_command(label=tr('关于与使用限制'), command=lambda: messagebox.showinfo('DKI-MDM Studio V2.3.2', tr('本地研究原型。角色资格需人工确认；逐接口最小组合不等于全局最优。\n示例为假设数据，不用于临床决策。\n完整操作说明见 README.md。'), parent=self))
        menu.add_cascade(label=tr('帮助'), menu=h)
        self.config(menu=menu)

    def s(self):
        return m.stage(self.p)

    def es(self):
        return self.p['experts']

    def ints(self):
        return m.interfaces(self.p)

    def ilist(self):
        return [(i['id'], i['label']) for i in self.ints()]

    def elist(self):
        return [(e['id'], e['name']) for e in self.es()]

    def klist(self):
        return [(k['id'], k['name']) for k in self.p['knowledge']]

    def ask(self, txt, initial='', integer=False, lo=0, hi=5):
        if integer:
            return simpledialog.askinteger(tr('编辑'), txt, initialvalue=initial if initial is not None else lo, minvalue=lo, maxvalue=hi, parent=self)
        return simpledialog.askstring(tr('编辑'), txt, initialvalue=initial, parent=self)

    def number(self, txt, initial=0, minimum=0):
        return simpledialog.askfloat(tr('编辑'), txt, initialvalue=initial, minvalue=minimum, parent=self)

    def change(self):
        self.dirty = True
        self.preview = None
        self.refresh()

    def refresh(self):
        self.project_label.config(text=self.p['name'] + ('  *' if self.dirty else ''))
        self.title('DKI-MDM Studio 2.3.2 — ' + self.p['name'] + (' *' if self.dirty else ''))
        self.stage_combo['values'] = [s['name'] for s in self.p['stages']]
        self.stage_combo.current(next((i for i, s in enumerate(self.p['stages']) if s['id'] == self.p['active'])))
        self.refresh_current()

    def refresh_current(self):
        if not self.nb.select():
            return
        n = self.nb.tab(self.nb.select(), 'text')
        getattr(self, {tr('总览 MDM'): 'refresh_overview', tr('领域与人员'): 'refresh_entities', tr('结构 M / 知识 K'): 'refresh_mk', tr('人员能力 H'): 'refresh_h', tr('接口需求 Q / 转译资格 B'): 'refresh_qb', tr('能力匹配 C'): 'refresh_c', tr('人员优化 / 缺口'): 'refresh_plan', tr('资源配置 R'): 'refresh_r', tr('结构分析'): 'refresh_analysis', tr('多尺度分析'): 'refresh_time'}[n])()

    def confirm_dirty(self):
        if not self.dirty:
            return True
        v = messagebox.askyesnocancel(tr('保存项目'), tr('项目有未保存修改，是否保存？'), parent=self)
        return False if v is None else self.save() if v else True

    def replace(self, p, path=None):
        self.p = p
        self.path = path
        self.dirty = False
        self.preview = None
        self.row_filter.set(tr('全部'))
        self.col_filter.set(tr('全部'))
        self.refresh()
        self.status.set(tr('项目已载入；V1导入不会自动虚构H/Q/B数据。'))

    def open(self):
        if not self.confirm_dirty():
            return
        path = filedialog.askopenfilename(parent=self, filetypes=[('MDM JSON', '*.json'), (tr('全部'), '*.*')])
        if not path:
            return
        try:
            raw = json.loads(Path(path).read_text(encoding='utf-8-sig'))
            self.replace(m.migrate(raw), None if raw.get('version') == 1 or any(('seconds' in r for st in raw['stages'] for fld in ('T_tau', 'T_node') for r in st.get(fld, {}).values())) else path)
        except Exception as ex:
            messagebox.showerror(tr('项目导入失败'), localize_message(str(ex)), parent=self)

    def save(self, asnew=False):
        path = self.path if not asnew else None
        if not path:
            path = filedialog.asksaveasfilename(parent=self, defaultextension='.json', filetypes=[('MDM V2 JSON', '*.json')], initialfile='project_v2.json')
        if not path:
            return False
        try:
            atomic_save(self.p, path)
            self.path = path
            self.dirty = False
            self.refresh()
            self.status.set(tr('已保存：') + str(path))
            return True
        except Exception as ex:
            messagebox.showerror(tr('保存失败'), localize_message(str(ex)), parent=self)
            return False

    def close(self):
        if self.confirm_dirty():
            self.destroy()

    def new(self):
        if self.confirm_dirty():
            self.replace(localized_blank(m.blank()))

    def load_example(self, file):
        if self.confirm_dirty():
            self.replace(m.migrate(json.loads(example_path(ROOT, file).read_text(encoding='utf-8'))))
            if file in ('example_multiscale_v23.json', 'example_multilayer_v231.json'):
                self.tm_scope.set(tr('全部'))
                self.tm_kind.set('任务协调')
                self.tm_node_kind.set('组织状态变化')
                self.tm_measured.set(False)
                self.tm_k.set(6)
                self.tm_window.set('1')
                self.tm_unit.set('d')
                self.nb.select(self.tabs[tr('多尺度分析')])
                self.refresh_time()
                self.tm_nb.select(self.tm_tabs[tr('联合诊断')])

    def rename_project(self):
        v = self.ask(tr('项目名称'), self.p['name'])
        if v and v.strip():
            self.p['name'] = v.strip()
            self.change()

    def switch_stage(self, e=None):
        self.p['active'] = self.p['stages'][self.stage_combo.current()]['id']
        self.change()

    def manage_stage(self):
        w = tk.Toplevel(self)
        w.title(tr('阶段管理'))
        w.transient(self)
        outer = ttk.Frame(w, padding=12)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text=tr('研究阶段管理'), font=(self.font[0], 14, 'bold')).pack(anchor='w')
        ttk.Label(outer, text=tr('选中任意阶段进行操作；删除后需要保存项目才会写入文件。')).pack(anchor='w', pady=(3, 10))
        actions = ttk.Frame(outer)
        actions.pack(fill='x', pady=(0, 8))
        footer = ttk.Frame(outer)
        footer.pack(side='bottom', fill='x', pady=(8, 0))
        info = tk.StringVar()
        ttk.Label(footer, textvariable=info).pack(side='left', fill='x', expand=True)
        ttk.Button(footer, text=tr('关闭'), command=w.destroy).pack(side='right')
        area = ttk.Frame(outer)
        area.pack(fill='both', expand=True)
        tree = ttk.Treeview(area, columns=('name', 'state'), show='headings', selectmode='browse', height=7)
        tree.heading('name', text=tr('阶段名称'))
        tree.heading('state', text=tr('状态'))
        tree.column('name', width=round(390 * self.dpi_factor), minwidth=150, stretch=True)
        tree.column('state', width=round(110 * self.dpi_factor), minwidth=70, stretch=False, anchor='center')
        scroll = ttk.Scrollbar(area, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(fill='both', expand=True)

        def chosen():
            sel = tree.selection()
            return next((s for s in self.p['stages'] if sel and s['id'] == sel[0]), None)

        def update_buttons(event=None):
            ok = chosen() is not None
            for name, b in buttons.items():
                b.configure(state='normal' if name == 'new' or (ok and (name != 'delete' or len(self.p['stages']) > 1)) else 'disabled')
            info.set(f"{tr('共 ')}{len(self.p['stages'])}{tr(' 个阶段')}" + (tr(' · 至少保留一个阶段') if len(self.p['stages']) == 1 else ''))

        def reload(selected=None):
            tree.delete(*tree.get_children())
            for s in self.p['stages']:
                tree.insert('', 'end', iid=s['id'], values=(s['name'], tr('当前阶段') if s['id'] == self.p['active'] else ''))
            sid = selected or self.p['active']
            tree.selection_set(sid)
            tree.focus(sid)
            tree.see(sid)
            update_buttons()

        def act(mode):
            selected = chosen()
            if mode != 'new' and selected is None:
                return
            if mode == 'delete':
                if len(self.p['stages']) <= 1:
                    return messagebox.showwarning(tr('不能删除'), tr('至少保留一个阶段'), parent=w)
                if not messagebox.askyesno(tr('确认删除阶段'), f"{tr('确定删除「')}{selected['name']}{tr('」？\n\n该阶段的 M/K/Q/B/C/R、时间尺度、接口记录与人员配置将随阶段删除。其他阶段及项目公共人员、知识与领域数据不受影响。\n\n删除后请保存项目。')}", parent=w):
                    return
                sid = m.delete_stage(self.p, selected['id'])
            elif mode == 'open':
                sid = selected['id']
                self.p['active'] = sid
            else:
                initial = tr('新阶段') if mode == 'new' else selected['name'] + (tr(' 副本') if mode == 'copy' else '')
                n = simpledialog.askstring(tr('阶段名称'), tr('输入名称'), initialvalue=initial, parent=w)
                if not n or not n.strip():
                    return
                if mode == 'rename':
                    selected['name'] = n.strip()
                    sid = selected['id']
                else:
                    s = copy.deepcopy(selected) if mode == 'copy' else dict(M={}, K={}, C={}, R={}, notes={}, needs={}, Q={}, B={}, roles={}, selected={}, threshold=3, min_hours=1, T_tau={}, T_node={})
                    s.update(id=m.uid(), name=n.strip())
                    self.p['stages'].append(s)
                    sid = s['id']
                    self.p['active'] = sid
            self.change()
            reload(sid)
            self.status.set(tr('阶段管理已更新；请保存项目。'))
        buttons = {}
        for i, (label, mode) in enumerate([(tr('新增空阶段'), 'new'), (tr('复制所选阶段'), 'copy'), (tr('重命名所选'), 'rename'), (tr('删除所选阶段'), 'delete'), (tr('切换到所选'), 'open')]):
            b = ttk.Button(actions, text=label, command=lambda a=mode: act(a))
            b.grid(row=i // 3, column=i % 3, sticky='ew', padx=3, pady=3)
            buttons[mode] = b
        for j in range(3):
            actions.columnconfigure(j, weight=1)
        tree.bind('<<TreeviewSelect>>', update_buttons)
        tree.bind('<Double-1>', lambda e: act('open'))
        w.bind('<Escape>', lambda e: w.destroy())
        reload()
        w.update_idletasks()
        reqw, reqh = (w.winfo_reqwidth(), w.winfo_reqheight())
        maxw, maxh = (max(300, w.winfo_screenwidth() - 50), max(300, w.winfo_screenheight() - 100))
        w.geometry(f'{min(maxw, max(reqw, round(660 * self.dpi_factor)))}x{min(maxh, max(reqh, round(390 * self.dpi_factor)))}')
        w.minsize(min(maxw, max(reqw, round(460 * self.dpi_factor))), min(maxh, round(240 * self.dpi_factor)))
        w.resizable(True, True)
        w.grab_set()
        tree.focus_set()
        return w

    def build_overview(self):
        f = self.tabs[tr('总览 MDM')]
        self.metrics = ttk.Label(f, font=(self.font[0], 13, 'bold'))
        self.metrics.pack(anchor='w', pady=(0, 8))
        self.over = Matrix(f, self)
        self.over.pack(fill='both', expand=True)
        ttk.Label(f, text=tr('行依赖列；对角块是 DSM，非对角块是 DMM，橙色 * 表示块内至少一个重点知识接口。双击进入分块。'), wraplength=1000).pack(anchor='w', pady=6)

    def refresh_overview(self):
        s = self.s()
        ds = [(d['id'], d['name']) for d in self.p['domains']]
        es = m.elements(self.p)
        mp = {d: [e[2] for e in es if e[0] == d] for d, _ in ds}
        stars = {i['id'] for i in self.ints()}
        self.metrics.config(text=f"{len(ds)}{tr(' 个领域     ')}{len(es)}{tr(' 个要素     ')}{len(stars)}{tr(' 个 DMM*     ')}{len(self.es())}{tr(' 位人员/专家类     ')}{len(self.p['knowledge'])}{tr(' 个知识领域')}")

        def val(a, b):
            return max((s['M'].get(m.key(x, y), 0) for x in mp[a] for y in mp[b]), default=0)

        def highlight(a, b):
            return 'star' if any((m.key(x, y) in stars for x in mp[a] for y in mp[b])) else 'diag' if a == b else ''

        def go(a, b, v):
            self.row_filter.set(next((n for d, n in ds if d == a)))
            self.col_filter.set(next((n for d, n in ds if d == b)))
            self.nb.select(self.tabs[tr('结构 M / 知识 K')])
            self.refresh_mk()
        self.over.show(tr('领域分块 MDM'), ds, ds, val, edit=go, highlight=highlight, hint=tr('各块最大 M 等级'))

    def build_entities(self):
        f = self.tabs[tr('领域与人员')]
        pan = ttk.Panedwindow(f, orient='horizontal')
        pan.pack(fill='both', expand=True)
        lf = ttk.Frame(pan, padding=5)
        rf = ttk.Frame(pan, padding=5)
        pan.add(lf, weight=1)
        pan.add(rf, weight=1)
        ttk.Label(lf, text=tr('研究领域 / 要素'), font=(self.font[0], 12, 'bold')).pack(anchor='w')
        self.dt = ttk.Treeview(lf, show='tree', selectmode='browse')
        self.dt.pack(fill='both', expand=True, pady=5)
        buttons = ttk.Frame(lf)
        buttons.pack(fill='x')
        for text, cmd in [(tr('新增领域'), lambda: self.entity('domain', 'new')), (tr('新增要素'), lambda: self.entity('element', 'new')), (tr('重命名'), lambda: self.entity('tree', 'edit')), (tr('删除'), lambda: self.entity('tree', 'delete'))]:
            ttk.Button(buttons, text=text, command=cmd).pack(side='left', padx=2)
        ttk.Label(rf, text=tr('人员档案 / 可用工时（每周期）'), font=(self.font[0], 12, 'bold')).pack(anchor='w')
        self.et = ttk.Treeview(rf, columns=('name', 'cap', 'type'), show='headings', height=9, selectmode='browse')
        for c, n, w in [('name', tr('姓名 / 专家类别'), 210), ('cap', tr('工时'), 65), ('type', tr('人才类型（候选）'), 140)]:
            self.et.heading(c, text=n)
            self.et.column(c, width=w)
        self.et.pack(fill='both', expand=True, pady=5)
        b = ttk.Frame(rf)
        b.pack(fill='x')
        for t, a in [(tr('新增人员'), 'new'), (tr('编辑档案'), 'edit'), (tr('删除'), 'delete')]:
            ttk.Button(b, text=t, command=lambda x=a: self.entity('expert', x)).pack(side='left', padx=2)
        self.et.bind('<Double-1>', lambda e: self.entity('expert', 'edit'))
        ttk.Label(rf, text=tr('知识领域（H/Q列，可细化为子学科或知识点）'), font=(self.font[0], 11, 'bold')).pack(anchor='w', pady=(14, 0))
        self.kt = ttk.Treeview(rf, columns=('name',), show='headings', height=7, selectmode='browse')
        self.kt.heading('name', text=tr('知识项'))
        self.kt.pack(fill='both', expand=True, pady=5)
        b = ttk.Frame(rf)
        b.pack(fill='x')
        for t, a in [(tr('新增知识项'), 'new'), (tr('重命名'), 'edit'), (tr('删除'), 'delete')]:
            ttk.Button(b, text=t, command=lambda x=a: self.entity('knowledge', x)).pack(side='left', padx=2)

    def refresh_entities(self):
        for t in (self.dt, self.et, self.kt):
            t.delete(*t.get_children())
        for d in self.p['domains']:
            self.dt.insert('', 'end', iid='d:' + d['id'], text=d['name'], open=True)
            for e in d['elements']:
                self.dt.insert('d:' + d['id'], 'end', iid='e:' + e['id'], text=e['name'])
        for e in self.es():
            self.et.insert('', 'end', iid=e['id'], values=(e['name'], fmt(e['capacity']), tr(m.talent(self.p, e['id']))))
        for k in self.p['knowledge']:
            self.kt.insert('', 'end', iid=k['id'], values=(k['name'],))

    def entity(self, kind, mode):
        try:
            sel = self.dt.selection()
            x = None
            if kind == 'tree':
                if not sel:
                    return
                kind = 'domain' if sel[0].startswith('d:') else 'element'
                x = sel[0][2:]
            elif kind in ('expert', 'knowledge'):
                selected = (self.et if kind == 'expert' else self.kt).selection()
                x = selected[0] if selected else None
            if mode == 'delete':
                if x and messagebox.askyesno(tr('删除'), tr('删除该项及所有阶段相关引用？'), parent=self):
                    m.delete(self.p, kind, x)
                    self.row_filter.set(tr('全部'))
                    self.col_filter.set(tr('全部'))
                    self.change()
                return
            if kind == 'expert':
                if mode == 'edit' and (not x):
                    return
                self.expert_dialog(next((e for e in self.es() if e['id'] == x), None) if mode == 'edit' else None)
                return
            obj = None
            parent = None
            if kind == 'element':
                if mode == 'new':
                    if not sel:
                        return messagebox.showinfo(tr('新增要素'), tr('先选择一个领域或其子要素。'), parent=self)
                    did = sel[0][2:] if sel[0].startswith('d:') else self.dt.parent(sel[0])[2:]
                    parent = next((d for d in self.p['domains'] if d['id'] == did))['elements']
                else:
                    obj = next((e for d in self.p['domains'] for e in d['elements'] if e['id'] == x))
            else:
                parent = self.p['domains'] if kind == 'domain' else self.p['knowledge']
                obj = next((a for a in parent if a['id'] == x), None) if mode == 'edit' else None
            if mode == 'edit' and (not obj):
                return
            v = self.ask(tr('名称'), obj['name'] if obj else '')
            if not v or not v.strip():
                return
            if kind == 'domain' and any((d is not obj and d['name'] == v.strip() for d in self.p['domains'])):
                raise ValueError(tr('领域名称不可重复'))
            if obj:
                obj['name'] = v.strip()
            else:
                obj = dict(id=m.uid(), name=v.strip())
                if kind == 'domain':
                    obj['elements'] = []
                parent.append(obj)
            self.row_filter.set(tr('全部'))
            self.col_filter.set(tr('全部'))
            self.change()
        except Exception as ex:
            messagebox.showerror(tr('操作失败'), localize_message(str(ex)), parent=self)

    def make_dialog(self, title, size='760x620', minsize=(640, 420)):
        w = tk.Toplevel(self)
        w.title(title)
        w.transient(self)
        w.geometry(size)
        try:
            w.minsize(*minsize)
        except Exception:
            pass
        w.grab_set()
        return w

    def add_labeled_text(self, parent, label, initial='', height=8):
        ttk.Label(parent, text=label).pack(anchor='w', padx=15, pady=(8, 2))
        wrap = ttk.Frame(parent)
        wrap.pack(fill='both', expand=True, padx=15)
        txt = tk.Text(wrap, height=height, wrap='word', undo=True)
        vs = ttk.Scrollbar(wrap, orient='vertical', command=txt.yview)
        txt.configure(yscrollcommand=vs.set)
        txt.pack(side='left', fill='both', expand=True)
        vs.pack(side='right', fill='y')
        txt.insert('1.0', initial)
        return txt

    def expert_dialog(self, e):
        w = self.make_dialog(tr('人员档案'), size='760x650', minsize=(680, 560))
        body = ttk.Frame(w, padding=12)
        body.pack(fill='both', expand=True)
        v1 = tk.StringVar(value=e['name'] if e else '')
        v2 = tk.StringVar(value=str(e['capacity'] if e else 20))
        ttk.Label(body, text=tr('姓名 / 专家类别')).pack(anchor='w', pady=(0, 2))
        ttk.Entry(body, textvariable=v1).pack(fill='x')
        ttk.Label(body, text=tr('本周期可用接口工时')).pack(anchor='w', pady=(8, 2))
        ttk.Entry(body, textvariable=v2).pack(fill='x')
        a = self.add_labeled_text(body, tr('专业背景、研究经历'), e.get('profile', '') if e else '', height=9)
        b = self.add_labeled_text(body, tr('能力评分证据 / 评估人'), e.get('evidence', '') if e else '', height=9)
        hint = ttk.Label(body, text=tr('建议：专业背景中可记录第一专业、第二专业、代表项目与跨学科经历；评估证据中可记录评分依据、评估时间与评估人。'), wraplength=700)
        hint.pack(anchor='w', padx=2, pady=(8, 0))
        bottom = ttk.Frame(body)
        bottom.pack(fill='x', pady=(10, 0))

        def commit():
            try:
                import math
                cap = float(v2.get())
                name = v1.get().strip()
                if not name or not math.isfinite(cap) or cap < 0:
                    raise ValueError(tr('请填写姓名及非负有限工时'))
                obj = e if e is not None else {'id': m.uid()}
                obj.update(name=name, capacity=cap, profile=a.get('1.0', 'end-1c'), evidence=b.get('1.0', 'end-1c'))
                if e is None:
                    self.es().append(obj)
                w.destroy()
                self.change()
            except Exception as ex:
                messagebox.showerror(tr('输入错误'), localize_message(str(ex)), parent=w)
        ttk.Button(bottom, text=tr('取消'), command=w.destroy).pack(side='right', padx=4)
        ttk.Button(bottom, text=tr('保存档案'), command=commit, style='Accent.TButton').pack(side='right')

    def build_mk(self):
        f = self.tabs[tr('结构 M / 知识 K')]
        bar = ttk.Frame(f)
        bar.pack(fill='x', pady=(0, 8))
        self.mk_type = tk.StringVar(value='M')
        self.row_filter = tk.StringVar(value=tr('全部'))
        self.col_filter = tk.StringVar(value=tr('全部'))
        for n in ('M', 'K'):
            ttk.Radiobutton(bar, text=n, variable=self.mk_type, value=n, command=self.refresh_mk).pack(side='left')
        for label, var, attr in [(tr('行领域'), self.row_filter, 'row_combo'), (tr('列领域'), self.col_filter, 'col_combo')]:
            ttk.Label(bar, text=label).pack(side='left', padx=(10, 2))
            cb = ttk.Combobox(bar, textvariable=var, state='readonly', width=19)
            cb.pack(side='left')
            cb.bind('<<ComboboxSelected>>', lambda e: self.refresh_mk())
            setattr(self, attr, cb)
        ttk.Button(bar, text=tr('全部矩阵'), command=lambda: (self.row_filter.set(tr('全部')), self.col_filter.set(tr('全部')), self.refresh_mk())).pack(side='left', padx=5)
        ttk.Button(bar, text=tr('DMM*阈值'), command=self.threshold).pack(side='left', padx=5)
        self.mk = Matrix(f, self)
        self.mk.pack(fill='both', expand=True)

    def threshold(self):
        v = self.ask(tr('知识转译需求阈值（1—3）'), self.s()['threshold'], True, 1, 3)
        if v is not None:
            self.s()['threshold'] = v
            self.change()

    def refresh_mk(self):
        s = self.s()
        kind = self.mk_type.get()
        opts = [tr('全部')] + [d['name'] for d in self.p['domains']]
        self.row_combo['values'] = opts
        self.col_combo['values'] = opts
        for var in (self.row_filter, self.col_filter):
            if var.get() not in opts:
                var.set(tr('全部'))
        es = m.elements(self.p)
        ds = {e[2]: e[0] for e in es}
        rows = [(e[2], e[3]) for e in es if self.row_filter.get() in (tr('全部'), e[1])]
        cols = [(e[2], e[3]) for e in es if self.col_filter.get() in (tr('全部'), e[1])]
        stars = {i['id'] for i in self.ints()}

        def edit(a, b, old):
            if a == b or (kind == 'K' and (ds[a] == ds[b] or not s['M'].get(m.key(a, b), 0))):
                raise ValueError(tr('K仅可设置于已有跨领域结构依赖；自身依赖不可编辑。'))
            k = m.key(a, b)
            v = self.ask(f"{kind}{tr(' 等级 (0—3)')}", old, True, 0, 3)
            if v is None:
                return
            if v:
                s[kind][k] = v
            else:
                s[kind].pop(k, None)
                if kind == 'M':
                    s['K'].pop(k, None)
                    s['selected'].pop(k, None)
                    s.get('T_tau', {}).pop(k, None)
                    for name in ('R', 'roles'):
                        s[name] = {a: b for a, b in s[name].items() if not a.startswith(k + '|')}
            self.change()

        def high(a, b):
            return 'diag' if a == b else 'star' if m.key(a, b) in stars else 'off' if kind == 'K' and (ds[a] == ds[b] or not s['M'].get(m.key(a, b), 0)) else ''
        self.mk.show(kind + tr(' 矩阵'), rows, cols, lambda a, b: None if a == b or (kind == 'K' and (ds[a] == ds[b] or not s['M'].get(m.key(a, b), 0))) else s[kind].get(m.key(a, b), 0), kind=kind, edit=edit, highlight=high, hint=f"{tr('行依赖列；DMM*阈值 ')}{s['threshold']}")

    def build_h(self):
        f = self.tabs[tr('人员能力 H')]
        ttk.Label(f, text=tr('H：人员 × 知识领域。L0—L5；— 为未知，不能满足正等级要求。人才类型仅为规则候选，不等于资格认证。'), wraplength=1100).pack(anchor='w', pady=(0, 8))
        self.hm = Matrix(f, self)
        self.hm.pack(fill='both', expand=True)
        ttk.Button(f, text=tr('查看人才类型与能力档案'), command=lambda: self.nb.select(self.tabs[tr('领域与人员')])).pack(anchor='w', pady=6)

    def refresh_h(self):

        def edit(a, b, v):
            r = self.ask(tr('能力等级 L0—L5；输入 -1 清除为未知'), v if v is not None else -1, True, -1, 5)
            if r is not None:
                k = m.key(a, b)
                if r == -1:
                    self.p['H'].pop(k, None)
                else:
                    self.p['H'][k] = r
                self.change()
        self.hm.show(tr('H 人员知识能力'), self.elist(), self.klist(), lambda a, b: self.p['H'].get(m.key(a, b)), scale=5, edit=edit, hint=tr('0—5 等级；— 未评估'))

    def build_qb(self):
        f = self.tabs[tr('接口需求 Q / 转译资格 B')]
        b = ttk.Frame(f)
        b.pack(fill='x', pady=(0, 8))
        self.qb_type = tk.StringVar(value='Q')
        for label, v in [(tr('Q 知识门槛'), 'Q'), (tr('B 转译资格（人工确认）'), 'B')]:
            ttk.Radiobutton(b, text=label, variable=self.qb_type, value=v, command=self.refresh_qb).pack(side='left', padx=5)
        ttk.Button(b, text=tr('接口备注 / 交付与验收'), command=self.note_dialog).pack(side='right')
        self.qbm = Matrix(f, self)
        self.qbm.pack(fill='both', expand=True)
        self.qb_help = ttk.Label(f, wraplength=1100)
        self.qb_help.pack(anchor='w', pady=6)

    def refresh_qb(self):
        s = self.s()
        kind = self.qb_type.get()
        cols = self.klist() if kind == 'Q' else self.elist()

        def edit(a, b, v):
            r = self.ask(tr('最低知识等级 0—5；0=不要求') if kind == 'Q' else tr('0=未确认；1=经确认联合转译；2=经确认可牵头转译'), v, True, 0, 5 if kind == 'Q' else 2)
            if r is not None:
                s[kind][m.key(a, b)] = r
                self.change()
        self.qbm.show(kind + tr(' 接口能力'), self.ilist(), cols, lambda a, b: s[kind].get(m.key(a, b), 0), scale=5 if kind == 'Q' else 2, kind=kind, edit=edit, hint=tr('当前阶段重点接口'))
        self.qb_help.config(text=tr('Q 必须至少有一项正门槛，所有正门槛均为硬约束；不设置Q不会自动视为匹配。') if kind == 'Q' else tr('B 不由知识等级推导：至少1名已确认牵头者，或2名已确认可联合转译者。专业审批/临床安全另由授权专家负责。'))

    def choose_interface(self):
        ints = self.ints()
        if not ints:
            messagebox.showinfo(tr('接口'), tr('当前阶段没有DMM*'), parent=self)
            return None
        prompt = tr('选择接口编号：\n') + '\n'.join((f"{i + 1}. {x['label']}" for i, x in enumerate(ints)))
        v = self.ask(prompt, 1, True, 1, len(ints))
        return ints[v - 1] if v is not None else None

    def note_dialog(self):
        i = self.choose_interface()
        if not i:
            return
        s = self.s()
        w = self.make_dialog(i['label'], size='860x660', minsize=(720, 520))
        outer = ttk.Frame(w, padding=12)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text=tr('记录知识转译问题、负责人、交付物、证据与双方验收标准'), wraplength=820).pack(anchor='w')
        ttk.Label(outer, text=tr('建议记录：接口问题定义、负责人、参与专家、预期交付物、证据来源、双方验收标准、风险边界与需升级审批事项。'), wraplength=820).pack(anchor='w', pady=(4, 8))
        t = self.add_labeled_text(outer, tr('接口备注'), s['notes'].get(i['id'], ''), height=18)
        bottom = ttk.Frame(outer)
        bottom.pack(fill='x', pady=(10, 0))

        def commit():
            s['notes'][i['id']] = t.get('1.0', 'end-1c')
            w.destroy()
            self.change()
        ttk.Button(bottom, text=tr('取消'), command=w.destroy).pack(side='right', padx=4)
        ttk.Button(bottom, text=tr('保存备注'), command=commit, style='Accent.TButton').pack(side='right')

    def build_c(self):
        f = self.tabs[tr('能力匹配 C')]
        b = ttk.Frame(f)
        b.pack(fill='x', pady=(0, 8))
        self.c_type = tk.StringVar(value='auto')
        ttk.Radiobutton(b, text=tr('H/Q推导匹配率'), variable=self.c_type, value='auto', command=self.refresh_c).pack(side='left')
        ttk.Radiobutton(b, text=tr('兼容V1 C等级（可编辑）'), variable=self.c_type, value='manual', command=self.refresh_c).pack(side='left', padx=10)
        ttk.Button(b, text=tr('将匹配率同步到C等级'), command=self.sync).pack(side='right')
        self.cm = Matrix(f, self)
        self.cm.pack(fill='both', expand=True)
        ttk.Label(f, text=tr('匹配率为正门槛的截断覆盖比，仅作描述；非补偿性硬门槛和B资格由优化模块独立检查。无Q时不计算。'), wraplength=1100).pack(anchor='w', pady=6)

    def sync(self):
        if messagebox.askyesno(tr('同步'), tr('按 H/Q 覆盖率更新已设置Q的C等级（0/1/2/3），会覆盖这些接口原C值。是否继续？'), parent=self):
            m.sync_c(self.p)
            self.change()

    def refresh_c(self):
        s = self.s()
        auto = self.c_type.get() == 'auto'

        def edit(a, b, v):
            r = self.ask(tr('兼容V1 C等级 0—3'), v, True, 0, 3)
            if r is not None:
                s['C'][m.key(a, b)] = r
                self.change()
        self.cm.show(tr('C 匹配率') if auto else tr('C 等级'), self.ilist(), self.elist(), lambda a, b: m.score(self.p, s, a, b) if auto else s['C'].get(m.key(a, b), 0), scale=1 if auto else 3, kind='pct' if auto else 'normal', edit=None if auto else edit, hint=tr('匹配率不是专业资质'))

    def build_plan(self):
        f = self.tabs[tr('人员优化 / 缺口')]
        b = ttk.Frame(f)
        b.pack(fill='x', pady=(0, 8))
        ttk.Button(b, text=tr('计算当前阶段建议'), command=self.compute_plan, style='Accent.TButton').pack(side='left')
        ttk.Button(b, text=tr('应用建议至 R'), command=self.apply_plan).pack(side='left', padx=5)
        ttk.Button(b, text=tr('最少参与工时'), command=self.min_hours).pack(side='left')
        ttk.Button(b, text=tr('导出分析 CSV'), command=self.export_plan).pack(side='right')
        controls = ttk.Frame(f)
        controls.pack(fill='x', pady=(0, 4))
        self.plan_size = tk.IntVar(value=self.font[1])
        self.plan_font = tkfont.Font(root=self, family=self.font[0], size=self.font[1])
        self.plan_heading_font = tkfont.Font(root=self, family=self.font[0], size=self.font[1], weight='bold')
        ttk.Label(controls, text=tr('结果字号 (pt)')).pack(side='left')
        sp = ttk.Spinbox(controls, from_=8, to=28, textvariable=self.plan_size, width=5, command=self.resize_plan_columns)
        sp.pack(side='left', padx=4)
        sp.bind('<Return>', lambda e: self.resize_plan_columns())
        sp.bind('<FocusOut>', lambda e: self.resize_plan_columns())
        ttk.Button(controls, text=tr('自动调整列宽'), command=self.resize_plan_columns).pack(side='left', padx=5)
        ttk.Button(controls, text=tr('重置显示'), command=self.reset_plan_view).pack(side='left', padx=3)
        ttk.Label(controls, text=tr('拖动表头分隔线调整列宽；Shift+滚轮横向滚动')).pack(side='left', padx=8)
        ttk.Label(f, text=tr('逐接口按 K、M 优先级搜索最少人员，已分配工时从全阶段容量扣除。组合必须覆盖全部Q并满足B资格。不是全阶段全局最优。'), wraplength=1100).pack(anchor='w', pady=4)
        area = ttk.Frame(f)
        area.pack(fill='both', expand=True, pady=5)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.pt = ttk.Treeview(area, columns=('interface', 'status', 'people', 'hours'), show='headings', height=8, selectmode='browse', style='Plan.Treeview')
        self.plan_columns = [('interface', tr('接口（来源 → 目标）'), 240), ('status', tr('结果'), 150), ('people', tr('建议人员'), 210), ('hours', tr('需求工时（h）'), 110)]
        for c, t, w in self.plan_columns:
            self.pt.heading(c, text=t, anchor='w')
            self.pt.column(c, width=w, stretch=c == 'people', anchor='e' if c == 'hours' else 'w')
        self.pt.grid(row=0, column=0, sticky='nsew')
        self.plan_hs = ttk.Scrollbar(area, orient='horizontal', command=self.pt.xview)
        self.plan_hs.grid(row=1, column=0, sticky='ew')
        self.plan_vs = ttk.Scrollbar(area, orient='vertical', command=self.pt.yview)
        self.plan_vs.grid(row=0, column=1, sticky='ns')
        self.pt.configure(xscrollcommand=self.plan_hs.set, yscrollcommand=self.plan_vs.set)
        self.pt.bind('<<TreeviewSelect>>', lambda e: self.detail_plan())
        self.pt.bind('<Shift-MouseWheel>', lambda e: self.plan_scroll(-1 if e.delta > 0 else 1))
        self.pt.bind('<Shift-Button-4>', lambda e: self.plan_scroll(-1))
        self.pt.bind('<Shift-Button-5>', lambda e: self.plan_scroll(1))
        self.pt.bind('<Control-MouseWheel>', lambda e: self.plan_zoom(1 if e.delta > 0 else -1))
        self.pt.bind('<Control-Button-4>', lambda e: self.plan_zoom(1))
        self.pt.bind('<Control-Button-5>', lambda e: self.plan_zoom(-1))
        ttk.Label(f, text=tr('团队知识缺口与当前方案诊断'), font=(self.font[0], 11, 'bold')).pack(anchor='w', pady=(8, 4))
        detail_area = ttk.Frame(f)
        detail_area.pack(fill='both', expand=True)
        detail_area.rowconfigure(0, weight=1)
        detail_area.columnconfigure(0, weight=1)
        self.detail = tk.Text(detail_area, height=8, wrap='word', relief='flat', bg='white', fg=INK, padx=10, pady=8, font=self.plan_font)
        self.detail.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(detail_area, orient='vertical', command=self.detail.yview)
        sb.grid(row=0, column=1, sticky='ns')
        self.detail.configure(yscrollcommand=sb.set, state='disabled')
        self.resize_plan_columns()

    def plan_scroll(self, delta):
        self.pt.xview_scroll(delta, 'units')
        return 'break'

    def plan_zoom(self, delta):
        try:
            size = self.plan_size.get()
        except (tk.TclError, ValueError):
            size = self.font[1]
        self.plan_size.set(max(8, min(28, size + delta)))
        self.resize_plan_columns()
        return 'break'

    def reset_plan_view(self):
        self.plan_size.set(self.font[1])
        self.resize_plan_columns()
        self.pt.xview_moveto(0)

    def resize_plan_columns(self):
        try:
            size = max(8, min(28, self.plan_size.get()))
        except (tk.TclError, ValueError):
            size = self.font[1]
        self.plan_size.set(size)
        self.plan_font.configure(size=size)
        self.plan_heading_font.configure(size=size)
        style = ttk.Style(self)
        pad = max(16, round(22 * self.dpi_factor))
        style.configure('Plan.Treeview', font=self.plan_font, rowheight=max(round(28 * self.dpi_factor), self.plan_font.metrics('linespace') + max(8, round(12 * self.dpi_factor))))
        style.configure('Plan.Treeview.Heading', font=self.plan_heading_font, padding=(max(4, round(5 * self.dpi_factor)), max(3, round(4 * self.dpi_factor))))
        rows = [self.pt.item(item, 'values') for item in self.pt.get_children()]
        for j, (c, title, base) in enumerate(self.plan_columns):
            minimum = self.plan_heading_font.measure(title) + pad
            content = max((self.plan_font.measure(str(row[j])) + pad for row in rows if len(row) > j), default=0)
            width = max(minimum, content, round(base * self.dpi_factor * size / self.font[1]))
            self.pt.column(c, minwidth=minimum, width=width, stretch=c == 'people')

    def min_hours(self):
        v = self.number(tr('每名入选人员最少参与工时（人时/周期）'), self.s()['min_hours'], 0.01)
        if v is not None:
            self.s()['min_hours'] = v
            self.change()

    def compute_plan(self):
        try:
            self.status.set(tr('正在搜索接口人员组合…'))
            self.update_idletasks()
            self.preview = m.plan(self.p)
            self.refresh_plan()
            self.resize_plan_columns()
            self.status.set(tr('建议计算完成；未修改原资源矩阵。'))
        except Exception as ex:
            messagebox.showerror(tr('计算失败'), localize_message(str(ex)), parent=self)

    def set_text(self, text):
        self.detail.config(state='normal')
        self.detail.delete('1.0', 'end')
        self.detail.insert('1.0', text)
        self.detail.config(state='disabled')

    def refresh_plan(self):
        self.pt.delete(*self.pt.get_children())
        s = self.s()
        names = dict(self.elist())
        kn = dict(self.klist())
        ids = list(names)
        rows = {x['id']: x for x in self.preview['results']} if self.preview else {}
        lines = []
        for i in self.ints():
            ik = i['id']
            r = rows.get(ik, {})
            q = m.requirements(self.p, s, ik)
            gap = m.gaps(self.p, s, ik, ids)
            available = [f"{kn[k]}{tr(' 缺 L')}{v}" for k, v in gap.items() if v]
            self.pt.insert('', 'end', iid=ik, values=(i['label'], tr(r.get('status', tr('未计算') if q else tr('未设置Q'))), tr('、').join((names[e] for e in r.get('group', []))), fmt(s['needs'].get(ik, 16))))
            if not q:
                lines.append(i['label'] + tr('：尚未设置Q，不能计算。'))
            elif available:
                lines.append(i['label'] + tr('：') + tr('；').join(available))
            elif not m.bridge_ok(s, ik, ids):
                lines.append(i['label'] + tr('：团队知识可覆盖，但缺经确认的转译资格。'))
        if not getattr(self, 'plan_initial_fit', False) and self.pt.get_children():
            self.resize_plan_columns()
            self.plan_initial_fit = True
        self.set_text((tr('全团队能力缺口（不考虑工时）：\n') + '\n'.join(lines) if lines else tr('当前已定义接口未发现全团队知识/转译资格缺口；不代表各接口可在有限工时内同时满足。')) + tr('\n\n选择接口可查看详细门槛、人员和角色。'))

    def detail_plan(self):
        sel = self.pt.selection()
        if not sel:
            return
        ik = sel[0]
        s = self.s()
        names = dict(self.elist())
        kn = dict(self.klist())
        q = m.requirements(self.p, s, ik)
        row = next((x for x in (self.preview or {}).get('results', []) if x['id'] == ik), {})
        group = row.get('group', [])
        lines = [next((i['label'] for i in self.ints() if i['id'] == ik)), tr('最少参与工时：') + fmt(s['min_hours']) + tr('；需求：') + fmt(s['needs'].get(ik, 16)), tr('知识门槛 / 全团队最高等级 / 建议组合最高等级：')]
        for k, v in q.items():
            allv = max((self.p['H'].get(m.key(e, k), 0) for e in names), default=0)
            gv = max((self.p['H'].get(m.key(e, k), 0) for e in group), default=0)
            lines.append(f"  {kn[k]}{tr('：L')}{v} / L{allv} / " + (f'L{gv}' if group else '—') + (tr('  [全团队有缺口]') if allv < v else ''))
        if not q:
            lines.append(tr('未设置Q。'))
        if row:
            lines.append(tr('搜索结果：') + tr(row['status']) + tr('；检查组合数：') + str(row['tested']))
            for e in group:
                lines.append(f"  {names[e]}{tr('：')}{tr(self.preview['roles'][m.key(ik, e)])}{tr('，')}{fmt(self.preview['R'][m.key(ik, e)])} h")
        lines.append(tr('接口备注：') + s['notes'].get(ik, ''))
        self.set_text('\n'.join(lines))

    def apply_plan(self):
        if not self.preview:
            return messagebox.showinfo(tr('应用'), tr('请先计算建议。'), parent=self)
        n = sum((bool(r['group']) for r in self.preview['results']))
        total = len(self.preview['results'])
        if not messagebox.askyesno(tr('应用建议'), f"{n}/{total}{tr(' 个接口已找到方案。应用将覆盖当前阶段全部R和角色；未找到方案的接口将保持未分配。继续？')}", parent=self):
            return
        self.s()['R'] = copy.deepcopy(self.preview['R'])
        self.s()['roles'] = copy.deepcopy(self.preview['roles'])
        self.s()['selected'] = copy.deepcopy(self.preview['selected'])
        m.sync_c(self.p)
        self.change()
        self.nb.select(self.tabs[tr('资源配置 R')])

    def export_plan(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if not path:
            return
        s = self.s()
        names = dict(self.elist())
        kn = dict(self.klist())
        rows = {x['id']: x for x in self.preview['results']} if self.preview else {}
        try:
            with open(path, 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.writer(f)
                w.writerow([tr('接口'), tr('结果'), tr('人员'), tr('角色'), tr('工时'), tr('全团队知识缺口'), tr('转译资格覆盖'), tr('备注')])
                for i in self.ints():
                    ik = i['id']
                    r = rows.get(ik, {})
                    gap = tr('；').join((f"{kn[k]}{tr(':缺')}{v}{tr('级')}" for k, v in m.gaps(self.p, s, ik, list(names)).items() if v))
                    group = r.get('group', []) or ['']
                    for e in group:
                        w.writerow([i['label'], tr(r.get('status', tr('未计算'))), names.get(e, ''), tr((self.preview or {}).get('roles', {}).get(m.key(ik, e), '')), (self.preview or {}).get('R', {}).get(m.key(ik, e), ''), gap, tr('满足') if m.bridge_ok(s, ik, list(names)) else tr('未满足'), s['notes'].get(ik, '')])
            self.status.set(tr('已导出 ') + path)
        except Exception as ex:
            messagebox.showerror(tr('导出失败'), localize_message(str(ex)), parent=self)

    def build_r(self):
        f = self.tabs[tr('资源配置 R')]
        b = ttk.Frame(f)
        b.pack(fill='x', pady=(0, 8))
        ttk.Button(b, text=tr('设置接口工时需求'), command=self.need_dialog).pack(side='left')
        ttk.Button(b, text=tr('V2 人员与工时优化'), command=lambda: self.nb.select(self.tabs[tr('人员优化 / 缺口')]), style='Accent.TButton').pack(side='left', padx=5)
        ttk.Button(b, text=tr('V1 兼容工时分配'), command=self.legacy_allocate).pack(side='left')
        ttk.Button(b, text=tr('接口备注'), command=self.note_dialog).pack(side='left', padx=5)
        ttk.Button(b, text=tr('查看角色'), command=self.show_roles).pack(side='right')
        self.rlabel = ttk.Label(f, wraplength=1100)
        self.rlabel.pack(anchor='w', pady=4)
        self.rm = Matrix(f, self)
        self.rm.pack(fill='both', expand=True)
        self.warn = tk.Text(f, height=5, wrap='word', bg='white', relief='flat', fg=INK)
        self.warn.pack(fill='x', pady=(8, 0))
        self.warn.config(state='disabled')

    def need_dialog(self):
        i = self.choose_interface()
        if not i:
            return
        v = self.number(tr('接口需求人时 / 周期'), self.s()['needs'].get(i['id'], 16))
        if v is not None:
            self.s()['needs'][i['id']] = v
            self.change()

    def legacy_allocate(self):
        if messagebox.askyesno(tr('V1分配'), tr('V1算法只按C等级和工时贪心分配，不保证Q知识门槛或B资格，将覆盖现有R。是否继续？'), parent=self):
            self.s()['R'] = m.legacy.allocate(dict(self.p, version=1))
            self.s()['selected'] = {}
            self.s()['roles'] = {}
            self.change()

    def show_roles(self):
        s = self.s()
        names = dict(self.elist())
        il = dict(self.ilist())
        w = tk.Toplevel(self)
        w.title(tr('接口人员角色（建议，须重新审核）'))
        w.geometry('800x440')
        t = tk.Text(w, wrap='word')
        t.pack(fill='both', expand=True)
        t.insert('1.0', '\n'.join((f"{il.get(k.rsplit('|', 1)[0], k)} | {names.get(k.rsplit('|', 1)[1], '?')} | {tr(v)} | {fmt(s['R'].get(k, 0))} h" for k, v in s['roles'].items() if k.rsplit('|', 1)[0] in il)) or tr('尚无自动建议角色。'))
        t.config(state='disabled')

    def refresh_r(self):
        s = self.s()
        report = m.review(self.p)
        rows = [(i['id'], i['label'] + f" [{fmt(i['allocated'])}/{fmt(i['need'])}h]") for i in report['interfaces']]
        cols = [(e['id'], e['name'] + f" [{fmt(report['load'][e['id']])}/{fmt(e['capacity'])}h]") for e in self.es()]

        def edit(a, b, v):
            n = self.number(tr('接口投入工时'), v)
            if n is not None:
                s['R'][m.key(a, b)] = n
                s['roles'] = {k: r for k, r in s['roles'].items() if not k.startswith(a + '|')}
                s['selected'].pop(a, None)
                self.change()
        scale = max([1] + [s['R'].get(m.key(a, b), 0) for a, _ in rows for b, _ in cols])
        self.rm.show(tr('R 专家工时'), rows, cols, lambda a, b: s['R'].get(m.key(a, b), 0), scale=scale, edit=edit, hint=tr('人时/周期；行=已分配/需求；列=已占用/容量'))
        gap = sum((i['gap'] for i in report['interfaces']))
        self.rlabel.config(text=f"{tr('当前阶段：总投入 ')}{fmt(report['total'])}{tr(' h  |  未满足需求 ')}{fmt(gap)}{tr(' h  |  约束提示 ')}{len(report['warnings'])}{tr(' 项')}")
        self.warn.config(state='normal')
        self.warn.delete('1.0', 'end')
        self.warn.insert('1.0', '\n'.join(map(localize_message, report['warnings'])) or tr('当前未发现已分配工时超额或知识门槛问题。未分配接口仍需检查工时缺口。'))
        self.warn.config(state='disabled')

def main():
    load_preference()
    state = None
    while True:
        app = App(state[1] if state else None)
        if state:
            _, _, app.path, app.dirty, tab, geometry, app.preview = state
            app.geometry(geometry)
            app.nb.select(tab)
            app.refresh()
            app.status.set('Language changed. Project content is unchanged; use File > Load example for English example names.' if language()=='en' else '已切换语言。项目内容保持原文；可通过文件菜单载入中文示例。')
        app.mainloop()
        state = getattr(app, 'switch_state', None)
        if state is None:
            break
        set_language(state[0], persist=True)
if __name__ == '__main__':
    main()
