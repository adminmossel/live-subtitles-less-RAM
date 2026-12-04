"""Kleine set eigen Tkinter-onderdelen voor een moderne, donkere interface (geen extra pakketten nodig)."""
import tkinter as tk

BG, SIDE, CARD, CARD2, LINE = '#0f0f1a', '#0a0a13', '#171728', '#23233a', '#2e2e4a'
FG, MUTED, FAINT = '#f2f1ff', '#9593b0', '#6d6b88'
ACC, ACC_D, ACC_SOFT = '#7c6cff', '#6657e6', '#35305f'
GOOD, WARN, ERR = '#22c55e', '#f59e0b', '#ef4444'
FONT = 'Segoe UI'


def font(size=10, bold=False): return (FONT, size, 'bold' if bold else 'normal')


def label(parent, text='', size=9, color=MUTED, bold=False, bg=None, **kw):
    return tk.Label(parent, text=text, bg=bg or parent['bg'], fg=color, font=font(size, bold), **kw)


class Button(tk.Label):
    """Platte knop met hover-effect. kind: primary, ghost, danger."""
    KINDS = {'primary': (ACC, ACC_D, '#ffffff'), 'ghost': (CARD2, LINE, FG), 'danger': (ERR, '#dc2626', '#ffffff')}

    def __init__(self, parent, text, command, kind='primary', size=10, padx=16, pady=8):
        self.bgc, self.hov, self.fgc = self.KINDS[kind]
        super().__init__(parent, text=text, bg=self.bgc, fg=self.fgc, font=font(size, True), padx=padx, pady=pady, cursor='hand2')
        self.command = command; self.enabled = True
        self.bind('<Enter>', lambda e: self.enabled and super(Button, self).configure(bg=self.hov))
        self.bind('<Leave>', lambda e: super(Button, self).configure(bg=self.bgc))
        self.bind('<Button-1>', lambda e: self.enabled and self.command and self.command())

    def style(self, kind=None, text=None, enabled=None):
        if kind: self.bgc, self.hov, self.fgc = self.KINDS[kind]
        if enabled is not None: self.enabled = enabled
        tk.Label.configure(self, bg=self.bgc if self.enabled else CARD2, fg=self.fgc if self.enabled else FAINT,
                           cursor='hand2' if self.enabled else 'arrow', **({'text': text} if text is not None else {}))


class Switch(tk.Canvas):
    """Aan/uit-schakelaar (zoals in moderne apps)."""
    def __init__(self, parent, value=False, command=None, bg=None):
        super().__init__(parent, width=42, height=22, bg=bg or parent['bg'], highlightthickness=0, cursor='hand2')
        self.value, self.command = bool(value), command
        self.bind('<Button-1>', self._click); self._draw()

    def _draw(self):
        self.delete('all'); on = self.value
        self.create_oval(1, 1, 21, 21, fill=ACC if on else CARD2, outline=ACC if on else LINE)
        self.create_oval(21, 1, 41, 21, fill=ACC if on else CARD2, outline=ACC if on else LINE)
        self.create_rectangle(11, 1, 31, 22, fill=ACC if on else CARD2, outline=ACC if on else CARD2)
        x = 31 if on else 11
        self.create_oval(x - 8, 3, x + 8, 19, fill='#ffffff', outline='')

    def _click(self, e=None): self.set(not self.value, notify=True)

    def set(self, v, notify=False):
        self.value = bool(v); self._draw()
        if notify and self.command: self.command(self.value)

    def get(self): return self.value


class Seg:
    """Keuzeknoppen naast elkaar (zoals een schakelaar), met titel en een kleine regel eronder."""
    def __init__(self, parent, options, on_change, compact=False, bg=CARD):
        self.on_change, self.value, self.items, self.enabled = on_change, None, {}, True
        self.bg = bg
        self.frame = tk.Frame(parent, bg=bg)
        for i, (val, title, sub) in enumerate(options):
            f = tk.Frame(self.frame, bg=CARD2, cursor='hand2', highlightthickness=2, highlightbackground=CARD2)
            tl = tk.Label(f, text=title, bg=CARD2, fg=FG, font=font(10, True), cursor='hand2')
            sl = tk.Label(f, text=sub, bg=CARD2, fg=MUTED, font=font(8), cursor='hand2')
            tl.pack(padx=8, pady=(7, 0)); sl.pack(padx=8, pady=(0, 7))
            if compact or not sub: sl.pack_forget(); tl.pack_configure(pady=7)
            f.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else 6, 0)); self.frame.columnconfigure(i, weight=1, uniform='s')
            for w in (f, tl, sl): w.bind('<Button-1>', lambda e, v=val: self.click(v))
            self.items[val] = (f, tl, sl)

    def click(self, v):
        if self.enabled: self.set(v); self.on_change(v)

    def set(self, v):
        self.value = v
        for val, (f, tl, sl) in self.items.items():
            sel = val == v; c = ACC_SOFT if sel else CARD2
            f.configure(bg=c, highlightbackground=ACC if sel else CARD2); tl.configure(bg=c, fg='#fff' if sel else FG); sl.configure(bg=c)

    def sub(self, v, text, color=MUTED):
        if v in self.items: self.items[v][2].configure(text=text, fg=color)

    def lock(self, on):
        self.enabled = not on
        for f, tl, sl in self.items.values():
            for w in (f, tl, sl): w.configure(cursor='arrow' if on else 'hand2')


class Slider(tk.Frame):
    """Schuif met een waarde ernaast (met duidelijk zichtbare paarse knop)."""
    def __init__(self, parent, lo, hi, value, command, fmt='{:.0f}', bg=CARD, length=220, res=1):
        super().__init__(parent, bg=bg)
        from tkinter import ttk
        st = ttk.Style(self); st.configure('Acc.Horizontal.TScale', background=ACC, troughcolor=CARD2, bordercolor=CARD2, lightcolor=ACC, darkcolor=ACC)
        st.map('Acc.Horizontal.TScale', background=[('active', '#9a8cff')])
        self.fmt, self.command, self.res = fmt, command, res
        self.var = tk.DoubleVar(value=value)
        self.scale = ttk.Scale(self, from_=lo, to=hi, orient='horizontal', variable=self.var, length=length, style='Acc.Horizontal.TScale', command=self._moved)
        self.val = tk.Label(self, text=fmt.format(value), bg=bg, fg=FG, font=font(9, True), width=6, anchor='e')
        self.scale.pack(side='left', fill='x', expand=True); self.val.pack(side='left', padx=(8, 0))
        self._last = None

    def _moved(self, v):
        v = round(float(v) / self.res) * self.res
        if v == self._last: return
        self._last = v; self.val.configure(text=self.fmt.format(v)); self.command(v)

    def set(self, v): self.var.set(v); self._last = v; self.val.configure(text=self.fmt.format(float(v)))


class Swatch(tk.Frame):
    """Gekleurd vlak: klik om een kleur te kiezen."""
    def __init__(self, parent, color, command, bg=CARD):
        super().__init__(parent, bg=bg)
        self.color, self.command = color, command
        self.box = tk.Label(self, bg=color, width=4, height=1, cursor='hand2', highlightthickness=2, highlightbackground=LINE)
        self.hex = tk.Label(self, text=color.upper(), bg=bg, fg=MUTED, font=font(8))
        self.box.pack(side='left'); self.hex.pack(side='left', padx=(8, 0))
        self.box.bind('<Button-1>', self._pick)

    def _pick(self, e=None):
        from tkinter import colorchooser
        c = colorchooser.askcolor(color=self.color, parent=self.winfo_toplevel())[1]
        if c: self.set(c); self.command(c)

    def set(self, c): self.color = c; self.box.configure(bg=c); self.hex.configure(text=c.upper())


class ScrollFrame(tk.Frame):
    """Pagina die kan scrollen. Zet je onderdelen in .body"""
    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = tk.Scrollbar(self, orient='vertical', command=self.canvas.yview, bg=CARD2, troughcolor=bg, bd=0, highlightthickness=0, width=10)
        self.body = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window(0, 0, window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side='right', fill='y'); self.canvas.pack(side='left', fill='both', expand=True)
        self.bind_all('<MouseWheel>', self._wheel, add='+')

    def _wheel(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
            while w is not None and w is not self: w = w.master
            if w is self and self.winfo_ismapped() and self.body.winfo_height() > self.canvas.winfo_height():
                self.canvas.yview_scroll(-1 if e.delta > 0 else 1, 'units')
        except Exception: pass
