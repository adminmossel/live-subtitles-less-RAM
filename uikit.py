"""Kleine set Tkinter-onderdelen voor een gewone, overzichtelijke Windows-interface (geen extra pakketten).

Gebruikt het ingebouwde Windows-thema van ttk, zodat knoppen, keuzelijsten en tabbladen eruitzien zoals in
andere Windows-programma's. De kleuren hieronder zijn alleen voor tekst en de transcriptlijst."""
import tkinter as tk
from tkinter import ttk

BG, SIDE, CARD, CARD2, LINE = '#f0f0f0', '#f0f0f0', '#ffffff', '#ffffff', '#c8c8c8'
FG, MUTED, FAINT = '#1a1a1a', '#5f5f5f', '#8a8a8a'
ACC, ACC_D, ACC_SOFT = '#0a58ca', '#084298', '#dbe8fb'
GOOD, WARN, ERR = '#1a7f37', '#b45309', '#c62828'
FONT = 'Segoe UI'


def font(size=10, bold=False): return (FONT, size, 'bold' if bold else 'normal')


def setup_theme(root):
    st = ttk.Style(root)
    for name in ('vista', 'winnative', 'clam'):
        if name in st.theme_names():
            try: st.theme_use(name); break
            except tk.TclError: pass
    root.option_add('*Font', f'{{{FONT}}} 10')
    st.configure('.', font=font(10))
    st.configure('TNotebook.Tab', padding=(16, 7), font=font(10))
    st.configure('TLabelframe.Label', font=font(10, True))
    st.configure('Big.TButton', font=font(12, True), padding=(26, 10))
    return st


class Lbl(ttk.Label):
    """Label die ook fg= begrijpt, zodat statusregels eenvoudig van kleur kunnen wisselen."""
    def configure(self, cnf=None, **kw):
        if 'fg' in kw: kw['foreground'] = kw.pop('fg')
        kw.pop('bg', None)
        return super().configure(cnf, **kw) if cnf else super().configure(**kw)
    config = configure


def label(parent, text='', size=9, color=MUTED, bold=False, bg=None, **kw):
    return Lbl(parent, text=text, foreground=color, font=font(size, bold), **kw)


class Button(ttk.Button):
    """Knop met .style(kind, text, enabled). big=True voor de grote start/stop-knop."""
    def __init__(self, parent, text, command, kind='ghost', size=None, padx=None, pady=None, big=False):
        super().__init__(parent, text=text, command=command, style='Big.TButton' if big else 'TButton')

    def style(self, kind=None, text=None, enabled=None):
        if text is not None: self.configure(text=text)
        if enabled is not None: self.state(['!disabled'] if enabled else ['disabled'])


class AccentButton(tk.Label):
    """Grote opvallende knop in de kleur van het logo (start) of rood (stop)."""
    KINDS = {'primary': ('#5b4bd6', '#4a3bc0'), 'danger': ('#c42b1c', '#a52314')}

    def __init__(self, parent, text, command, kind='primary', **_):
        self.kind = kind; self.command = command; self.enabled = True
        bg, self.hover = self.KINDS[kind]
        super().__init__(parent, text=text, bg=bg, fg='#ffffff', font=font(13, True), padx=30, pady=11, cursor='hand2')
        self.bind('<Enter>', lambda e: self.enabled and tk.Label.configure(self, bg=self.KINDS[self.kind][1]))
        self.bind('<Leave>', lambda e: tk.Label.configure(self, bg=self.KINDS[self.kind][0] if self.enabled else '#b8b8c8'))
        self.bind('<Button-1>', lambda e: self.enabled and self.command and self.command())

    def style(self, kind=None, text=None, enabled=None):
        if kind: self.kind = kind
        if enabled is not None: self.enabled = enabled
        kw = dict(bg=self.KINDS[self.kind][0] if self.enabled else '#b8b8c8', cursor='hand2' if self.enabled else 'arrow')
        if text is not None: kw['text'] = text
        tk.Label.configure(self, **kw)


class Check(ttk.Checkbutton):
    """Keuzevakje; command krijgt True/False."""
    def __init__(self, parent, text, value=False, command=None):
        self.var = tk.BooleanVar(value=bool(value)); self.cb = command
        super().__init__(parent, text=text, variable=self.var, command=self._fire)

    def _fire(self):
        if self.cb: self.cb(self.var.get())

    def set(self, v, notify=False):
        self.var.set(bool(v))
        if notify: self._fire()

    def get(self): return self.var.get()


class Choice:
    """Keuze uit enkele opties met bolletjes. options: [(waarde, tekst)]. vertical=True zet ze onder elkaar."""
    def __init__(self, parent, options, on_change, vertical=False, **_):
        self.frame = ttk.Frame(parent); self.on_change = on_change; self.items = {}; self.var = tk.StringVar(value='')
        self.vals = [o[0] for o in options]
        for i, o in enumerate(options):
            rb = ttk.Radiobutton(self.frame, text=o[1], value=str(i), variable=self.var, command=lambda v=o[0]: self.on_change(v))
            if vertical: rb.pack(anchor='w', pady=2)
            else: rb.pack(side='left', padx=(0, 16))
            self.items[o[0]] = (rb, o[1])

    def set(self, v): self.var.set(str(self.vals.index(v)) if v in self.vals else '')

    def sub(self, v, text, color=None):
        if v in self.items: rb, base = self.items[v]; rb.configure(text=f'{base}  ({text})' if text else base)

    def lock(self, on):
        for rb, _ in self.items.values(): rb.state(['disabled'] if on else ['!disabled'])


class Slider(ttk.Frame):
    """Schuif met de waarde ernaast."""
    def __init__(self, parent, lo, hi, value, command, fmt='{:.0f}', bg=None, length=240, res=1):
        super().__init__(parent)
        self.fmt, self.command, self.res = fmt, command, res
        self.var = tk.DoubleVar(value=value)
        self.scale = ttk.Scale(self, from_=lo, to=hi, orient='horizontal', variable=self.var, length=length, command=self._moved)
        self.val = ttk.Label(self, text=fmt.format(value), width=7, anchor='e')
        self.scale.pack(side='left', fill='x', expand=True); self.val.pack(side='left', padx=(8, 0))
        self._last = None

    def _moved(self, v):
        v = round(float(v) / self.res) * self.res
        if v == self._last: return
        self._last = v; self.val.configure(text=self.fmt.format(v)); self.command(v)

    def set(self, v): self.var.set(v); self._last = v; self.val.configure(text=self.fmt.format(float(v)))


class Swatch(ttk.Frame):
    """Gekleurd vlak met knop om een kleur te kiezen."""
    def __init__(self, parent, color, command, text='Kies…', bg=None):
        super().__init__(parent)
        self.color, self.command, self.text = color, command, text
        self.box = tk.Label(self, bg=color, width=5, relief='solid', bd=1); self.box.pack(side='left')
        self.hex = ttk.Label(self, text=color.upper(), width=9); self.hex.pack(side='left', padx=8)
        ttk.Button(self, text=text, command=self._pick).pack(side='left')

    def _pick(self, e=None):
        from tkinter import colorchooser
        c = colorchooser.askcolor(color=self.color, parent=self.winfo_toplevel())[1]
        if c: self.set(c); self.command(c)

    def set(self, c): self.color = c; self.box.configure(bg=c); self.hex.configure(text=c.upper())


class ScrollFrame(ttk.Frame):
    """Pagina die kan scrollen. Zet je onderdelen in .body"""
    def __init__(self, parent):
        super().__init__(parent)
        bg = ttk.Style(self).lookup('TFrame', 'background') or BG
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=bg)
        self.sb = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.body = ttk.Frame(self.canvas)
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
