"""Automatische keuze tussen systeemaudio (wat je pc afspeelt) en de microfoon.

Beide bronnen luisteren mee; alleen de bron met geluid wordt doorgegeven aan de spraakherkenning. Systeemaudio
heeft voorrang als beide geluid hebben, en de laatst gebruikte bron wordt onthouden voor de volgende keer.
"""
import time

import numpy as np

SYSTEM, MIC = 'system', 'mic'


class AutoSelector:
    def __init__(self, sink, prefer=SYSTEM, threshold=0.006, hold_from_pref=2.5, hold_to_pref=1.0, on_switch=None, clock=time.monotonic):
        self.sink, self.thr, self.on_switch, self.clock = sink, threshold, on_switch, clock
        self.pref = prefer if prefer in (SYSTEM, MIC) else SYSTEM
        self.active = self.pref
        self.last_sig = {SYSTEM: None, MIC: None}
        self.hold = {'from_pref': hold_from_pref, 'to_pref': hold_to_pref}
        self.level = {SYSTEM: 0.0, MIC: 0.0}

    def _silent_for(self, kind, now):
        t = self.last_sig[kind]
        return float('inf') if t is None else now - t

    def feed(self, kind, a):
        if len(a) == 0: return
        now = self.clock()
        r = float(np.sqrt(np.mean(a * a)))
        self.level[kind] = max(r, self.level[kind] * 0.9)
        if r > self.thr: self.last_sig[kind] = now
        if kind != self.active and r > self.thr:
            need = self.hold['to_pref'] if kind == SYSTEM else self.hold['from_pref']   # terug naar systeemaudio gaat sneller
            if self._silent_for(self.active, now) >= need:
                self.active = kind
                if self.on_switch:
                    try: self.on_switch(kind)
                    except Exception: pass
        if kind == self.active: self.sink(a)
