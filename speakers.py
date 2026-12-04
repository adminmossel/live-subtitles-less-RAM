"""Lichtgewicht sprekerherkenning (alleen numpy, geen extra model, vrijwel geen extra RAM).

Per stukje spraak berekenen we een klein "stemvingerafdruk": gemiddelde MFCC-waarden (kleur van de stem) en de
mediane toonhoogte (F0). Daarna worden stemmen online gegroepeerd: lijkt een stuk op een bekende spreker, dan
krijgt het die spreker, anders een nieuwe (tot een maximum).

Eerlijk over de beperkingen: dit is een eenvoudige methode, geen neuraal netwerk. Het werkt het best bij 2 tot 3
sprekers met duidelijk verschillende stemmen, zonder dat ze door elkaar heen praten. Bij mengsels van stemmen,
veel achtergrondgeluid of sprekers met bijna dezelfde stem kan het misgaan.
"""
import numpy as np

SR = 16000
FRAME, HOP, NFFT, NMEL, NCEP = 400, 160, 512, 26, 13
MIN_VOICED_SECS = 0.6          # korter dan dit is te onbetrouwbaar om een spreker te bepalen

_FB = None
_DCT = None


def _hz2mel(f): return 2595.0 * np.log10(1.0 + f / 700.0)
def _mel2hz(m): return 700.0 * (10.0 ** (m / 2595.0) - 1.0)


def _tables():
    global _FB, _DCT
    if _FB is None:
        mel = np.linspace(_hz2mel(80.0), _hz2mel(7600.0), NMEL + 2)
        hz = _mel2hz(mel)
        bins = np.floor((NFFT + 1) * hz / SR).astype(int)
        fb = np.zeros((NMEL, NFFT // 2 + 1), np.float32)
        for i in range(1, NMEL + 1):
            l, c, r = bins[i - 1], bins[i], bins[i + 1]
            for k in range(l, c): fb[i - 1, k] = (k - l) / max(1, c - l)
            for k in range(c, r): fb[i - 1, k] = (r - k) / max(1, r - c)
        n = np.arange(NMEL)
        dct = np.cos(np.pi * np.outer(np.arange(NCEP), n + 0.5) / NMEL).astype(np.float32)
        _FB, _DCT = fb, dct
    return _FB, _DCT


def _frames(a, size):
    if len(a) < size: return np.zeros((0, size), np.float32)
    return np.lib.stride_tricks.sliding_window_view(a, size)[::HOP]


def features(audio):
    """Geeft dict(mfcc, f0, secs) of None als er te weinig spraak in zit."""
    a = np.asarray(audio, np.float32)
    if len(a) < FRAME * 2: return None
    a = np.append(a[0], a[1:] - 0.97 * a[:-1])                           # pre-emphasis
    fr = _frames(a, FRAME)
    if len(fr) == 0: return None
    rms = np.sqrt((fr * fr).mean(axis=1))
    gate = max(0.35 * float(np.percentile(rms, 90)), 0.002)
    voiced = rms > gate
    secs = float(voiced.sum()) * HOP / SR
    if secs < MIN_VOICED_SECS: return None
    fb, dct = _tables()
    spec = np.abs(np.fft.rfft(fr[voiced] * np.hanning(FRAME).astype(np.float32), NFFT, axis=1)) ** 2
    logmel = np.log(spec @ fb.T + 1e-10)
    mfcc = (logmel @ dct.T)[:, 1:NCEP].mean(axis=0)                        # c1..c12, zonder het volume (c0)
    return dict(mfcc=mfcc.astype(np.float32), f0=_pitch(np.asarray(audio, np.float32)), secs=secs)


def _pitch(a):
    """Mediane grondtoon in Hz (70 tot 400 Hz) met de YIN-methode; die maakt weinig octaaffouten.
    Geeft None als er te weinig duidelijke toonhoogte in zit (stemloos, ruis, muziek zonder toon)."""
    a = np.asarray(a, np.float32)
    size, j = 768, 384
    tmax = int(SR / 70) + 1
    fr = _frames(a, size)
    if len(fr) == 0: return None
    e = np.sqrt((fr[:, :j] ** 2).mean(axis=1))
    keep = e > max(0.35 * float(np.percentile(e, 90)), 0.002)
    fr = fr[keep]
    if len(fr) < 5: return None
    fr = fr - fr.mean(axis=1, keepdims=True)
    n = 2048
    c = np.fft.irfft(np.conj(np.fft.rfft(fr[:, :j], n, axis=1)) * np.fft.rfft(fr[:, :j + tmax], n, axis=1), n, axis=1)[:, :tmax]
    cs = np.concatenate([np.zeros((len(fr), 1), np.float32), np.cumsum(fr * fr, axis=1)], axis=1)
    e1 = cs[:, j:j + 1]
    tau = np.arange(tmax)
    e2 = cs[:, tau + j] - cs[:, tau]
    d = e1 + e2 - 2 * c
    d[:, 0] = 0
    cum = np.cumsum(d[:, 1:], axis=1)
    dn = np.ones_like(d); dn[:, 1:] = d[:, 1:] * tau[1:] / (cum + 1e-9)
    lo, hi = int(SR / 400), tmax - 1
    seg = dn[:, lo:hi]
    below = seg < 0.2
    first = below.argmax(axis=1)
    best = np.where(below.any(axis=1), first, seg.argmin(axis=1))
    # na de eerste dip nog het lokale minimum zoeken (zoals in YIN)
    lag = np.empty(len(fr), int)
    for i, k in enumerate(best):
        while k + 1 < seg.shape[1] and seg[i, k + 1] < seg[i, k]: k += 1
        lag[i] = k + lo
    ok = seg[np.arange(len(fr)), lag - lo] < 0.3
    if ok.sum() < 4: return None
    return float(np.median(SR / lag[ok]))


class Diarizer:
    """Houdt per gesprek de bekende stemmen bij. Spreker 0 is de eerste die gehoord wordt."""
    def __init__(self, max_speakers=3, sensitivity=1.0):
        self.max = max(1, int(max_speakers)); self.sens = float(sensitivity); self.reset()

    def reset(self):
        self.cent = []            # lijst van dict(mfcc, f0, w)
        self.cand = None          # kandidaat voor een nieuwe spreker (moet 2x kort na elkaar voorkomen)
        self.current = None; self.pending = None; self.pending_n = 0

    @property
    def count(self): return len(self.cent)

    @property
    def threshold(self): return 1.0 / max(0.3, self.sens)

    def dist(self, f, c):
        """0 = identiek. Hoofdzakelijk toonhoogte (0,22 octaaf verschil telt als 1), met stemkleur als lichte steun."""
        dm = float(np.linalg.norm(f['mfcc'] - c['mfcc'])) / 30.0
        dp = abs(float(np.log2(f['f0'] / c['f0']))) / 0.22
        return 0.8 * dp + 0.2 * dm

    def _update(self, c, f):
        w = c['w']; a = f['secs'] / (w + f['secs']) if w < 40 else 0.05
        c['mfcc'] = (1 - a) * c['mfcc'] + a * f['mfcc']
        c['f0'] = float(np.exp((1 - a) * np.log(c['f0']) + a * np.log(f['f0'])))
        c['w'] = w + f['secs']

    def assign(self, audio):
        """Geeft de spreker (0, 1, 2, ...) voor dit stukje audio, of de vorige spreker als het te kort/onzeker is."""
        f = features(audio)
        if f is None or not f['f0']: return self.current              # zonder meetbare toonhoogte beslissen we niet
        if not self.cent:
            self.cent.append(dict(mfcc=f['mfcc'].copy(), f0=f['f0'], w=f['secs'])); self.current = 0; return 0
        d = [self.dist(f, c) for c in self.cent]
        k = int(np.argmin(d)); dmin = d[k]; thr = self.threshold
        if dmin <= thr:
            self.cand = None; cand = k; self._update(self.cent[k], f)
            # duidelijk een andere bekende spreker dan de huidige: meteen wisselen
            if self.current is not None and k != self.current and dmin <= 0.6 * thr and d[self.current] >= 1.3 * thr:
                self.current = k; self.pending = None; self.pending_n = 0; return k
        elif len(self.cent) < self.max:
            clear = dmin >= 1.5 * thr                                       # heel anders dan alle bekende stemmen
            if clear or (self.cand is not None and self.dist(f, self.cand) <= thr):
                new = dict(mfcc=f['mfcc'].copy(), f0=f['f0'], w=f['secs']) if clear else self.cand
                if not clear: self._update(new, f)
                self.cent.append(new); self.cand = None; self.current = len(self.cent) - 1
                self.pending = None; self.pending_n = 0; return self.current
            self.cand = dict(mfcc=f['mfcc'].copy(), f0=f['f0'], w=f['secs']); return self.current
        else:
            cand = k
        # twijfelgeval: wisselen van spreker alleen als het beeld twee keer achter elkaar hetzelfde is (voorkomt flikkeren)
        if self.current is None or cand == self.current:
            self.current = cand; self.pending = None; self.pending_n = 0
        elif self.pending == cand:
            self.current = cand; self.pending = None; self.pending_n = 0
        else:
            self.pending = cand; self.pending_n = 0
        return self.current
