"""Globale sneltoetsen (werken ook als een ander programma, zoals een game, de focus heeft).

Gebruikt alleen de Windows-functie RegisterHotKey via ctypes, dus geen extra pakket. Er wordt geen toetsenbord
afgeluisterd: Windows meldt alleen dat precies jouw combinatie is ingedrukt.
"""
import os
import threading

MODS = {'ctrl': 0x2, 'control': 0x2, 'alt': 0x1, 'shift': 0x4, 'win': 0x8, 'windows': 0x8}
NAMED = {'space': 0x20, 'enter': 0x0D, 'tab': 0x09, 'esc': 0x1B, 'escape': 0x1B, 'pause': 0x13, 'insert': 0x2D,
         'delete': 0x2E, 'home': 0x24, 'end': 0x23, 'pageup': 0x21, 'pagedown': 0x22,
         'left': 0x25, 'up': 0x26, 'right': 0x27, 'down': 0x28}
MOD_NOREPEAT = 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012

# actie -> standaard combinatie
DEFAULTS = {'toggle': 'Ctrl+Alt+S', 'pause': 'Ctrl+Alt+P', 'hide': 'Ctrl+Alt+H', 'lock': 'Ctrl+Alt+L'}


def parse(combo):
    """'Ctrl+Alt+S' -> (modifiers, virtual-key). Gooit ValueError bij een ongeldige combinatie."""
    parts = [p.strip().lower() for p in str(combo).replace(' ', '').split('+') if p.strip()]
    if len(parts) < 2: raise ValueError('combo')
    mods, key = 0, None
    for p in parts:
        if p in MODS: mods |= MODS[p]
        elif key is not None: raise ValueError('combo')
        elif len(p) == 1 and p.isalnum(): key = ord(p.upper())
        elif p in NAMED: key = NAMED[p]
        elif p.startswith('f') and p[1:].isdigit() and 1 <= int(p[1:]) <= 12: key = 0x70 + int(p[1:]) - 1
        else: raise ValueError('combo')
    if key is None or mods == 0: raise ValueError('combo')            # altijd minstens één modifier, anders typ je er niet meer mee
    return mods, key


def normalize(combo):
    """Nette weergave, bijvoorbeeld 'ctrl + alt + s' -> 'Ctrl+Alt+S'. Gooit ValueError bij een ongeldige combinatie."""
    mods, key = parse(combo)
    out = [n for n, bit in (('Ctrl', 0x2), ('Alt', 0x1), ('Shift', 0x4), ('Win', 0x8)) if mods & bit]
    inv = {v: k for k, v in NAMED.items() if k not in ('control', 'escape', 'windows')}
    if 0x70 <= key <= 0x7B: out.append(f'F{key - 0x6F}')
    elif key in inv: out.append(inv[key].capitalize())
    else: out.append(chr(key))
    return '+'.join(out)


class HotkeyManager:
    """Registreert de combinaties in een eigen thread en roept callback(actie) aan als er één wordt ingedrukt."""
    def __init__(self, callback):
        self.callback = callback; self.thread = None; self.tid = None; self.result = {}

    @staticmethod
    def supported(): return os.name == 'nt'

    def start(self, mapping):
        """mapping: {actie: combinatie}. Geeft {actie: None (gelukt) of foutcode 'invalid'/'taken'/'unsupported'}."""
        self.stop()
        res, todo = {}, {}
        for action, combo in mapping.items():
            try: todo[action] = parse(combo)
            except ValueError: res[action] = 'invalid'
        if not todo: self.result = res; return res
        if not self.supported():
            res.update({a: 'unsupported' for a in todo}); self.result = res; return res
        ready = threading.Event(); status = {}
        self.thread = threading.Thread(target=self._loop, args=(todo, status, ready), daemon=True); self.thread.start()
        ready.wait(3)
        res.update({a: status.get(a, 'taken') if status.get(a) != 'ok' else None for a in todo})
        self.result = res
        return res

    def _loop(self, todo, status, ready):
        import ctypes
        from ctypes import wintypes as wt
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        self.tid = k.GetCurrentThreadId(); ids = {}
        for i, (action, (mods, vk)) in enumerate(todo.items(), start=1):
            if u.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk): ids[i] = action; status[action] = 'ok'
            else: status[action] = 'taken'
        ready.set()
        msg = wt.MSG()
        try:
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam in ids:
                    try: self.callback(ids[msg.wParam])
                    except Exception: pass
        finally:
            for i in ids: u.UnregisterHotKey(None, i)

    def stop(self):
        t, tid = self.thread, self.tid
        self.thread = self.tid = None
        if t and tid and self.supported():
            try:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception: pass
            t.join(timeout=2)
