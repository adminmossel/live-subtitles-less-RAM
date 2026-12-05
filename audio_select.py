"""Automatische keuze tussen systeemaudio (wat je pc afspeelt) en de microfoon.

Voorzichtig ingesteld, zodat je geen ruis uit de kamer ondertitelt terwijl je pc wel geluid maakt:
- Pc-geluid heeft altijd voorrang: zodra het weer klinkt, wordt er direct teruggeschakeld.
- De microfoon wordt pas gebruikt als pc-geluid minstens 5 seconden stil is en de microfoon daarna
  een luid, aanhoudend signaal heeft (iemand praat dichtbij).
"""
import time

import numpy as np

SYSTEM, MIC = 'system', 'mic'


class AutoSelector:
    def __init__(self, sink, prefer=SYSTEM, threshold=0.006, mic_threshold=0.02, system_quiet=5.0, mic_sustain=0.8, on_switch=None, clock=time.monotonic):
        self.sink, self.thr, self.mic_thr, self.on_switch, self.clock = sink, threshold, mic_threshold, on_switch, clock
        self.quiet, self.sustain = system_quiet, mic_sustain
        self.active = SYSTEM                                   # begint altijd met pc-geluid, net als de gewone modus
        self.t0 = clock(); self.last_sys = None; self.mic_since = None; self.sys_since = None
        self.level = {SYSTEM: 0.0, MIC: 0.0}

    def _switch(self, kind):
        self.active = kind
        if self.on_switch:
            try: self.on_switch(kind)
            except Exception: pass

    def feed(self, kind, a):
        if len(a) == 0: return
        now = self.clock()
        r = float(np.sqrt(np.mean(a * a)))
        self.level[kind] = max(r, self.level[kind] * 0.9)
        if kind == SYSTEM:
            if r > self.thr:
                self.last_sys = now
                if self.sys_since is None: self.sys_since = now
                if self.active == MIC and now - self.sys_since >= 0.3: self._switch(SYSTEM)      # terug naar pc-geluid
            else: self.sys_since = None
        else:
            if r > self.mic_thr:
                if self.mic_since is None: self.mic_since = now
                silent = now - (self.last_sys if self.last_sys is not None else self.t0)
                if self.active == SYSTEM and silent >= self.quiet and now - self.mic_since >= self.sustain: self._switch(MIC)
            else: self.mic_since = None
        if kind == self.active: self.sink(a)
