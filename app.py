"""Live Ondertitels - ondertitelt al het geluid van je pc (Windows), gratis en lokaal.
Spraakherkenning: faster-whisper (CTranslate2, CPU int8). Geluid: WASAPI loopback."""
import os, sys, re, gc, json, time, queue, shutil, types, threading, traceback, subprocess, urllib.request, urllib.parse
from pathlib import Path
import numpy as np
import audio_select, cleanup, hotkeys, insights, quality, speakers
from i18n import t, set_lang, lang_name, lang_names, LANG_CODES

VERSION = '1.1.0'
FROZEN = bool(getattr(sys, 'frozen', False))                                 # True in de geinstalleerde (PyInstaller) versie
BASE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))      # hier staan icoon en licenties
INSTALL_DIR = Path(sys.executable).resolve().parent if FROZEN else BASE     # hier staat het programma
APPDIR = Path(os.environ.get('APPDATA', str(Path.home()))) / 'LiveOndertitels'
APPDIR.mkdir(parents=True, exist_ok=True)
CONFIG = APPDIR / 'instellingen.json'
LOCAL = Path(os.environ.get('LOCALAPPDATA', str(APPDIR))) / 'LiveOndertitels'   # grote bestanden horen niet in Roaming
MODELS_DIR = LOCAL / 'models'
if sys.stderr is None or sys.stdout is None:              # pythonw heeft geen console
    sys.stdout = sys.stderr = open(APPDIR / 'log.txt', 'a', encoding='utf-8', buffering=1)
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')   # geen extra threads/geheugen in de tokenizer

SR = 16000
END_SILENCE = 0.7 * SR    # zo lang stil = einde van een zin: alles wat nog open staat wordt afgerond
MAX_BUF = 12              # seconden audio die we maximaal als context houden
SILENCE_RMS = 0.006

LANGS = {'Automatisch': 'auto', 'Nederlands': 'nl', 'Engels': 'en', 'Duits': 'de', 'Frans': 'fr',
         'Spaans': 'es', 'Italiaans': 'it', 'Portugees': 'pt', 'Japans': 'ja', 'Koreaans': 'ko',
         'Chinees': 'zh', 'Russisch': 'ru', 'Turks': 'tr', 'Arabisch': 'ar', 'Pools': 'pl'}
ALLOWED = {v for v in LANGS.values() if v != 'auto'}
TARGETS = {'Uit (geen vertaling)': 'none', **{k: v for k, v in LANGS.items() if v != 'auto'}}
SIZES = {'Klein': 22, 'Normaal': 28, 'Groot': 38}
# sleutel, titel, korte naam, ongeveer MB, uitleg
HF_BASE = 'https://huggingface.co'
REPOS = {'tiny': 'Systran/faster-whisper-tiny', 'base': 'Systran/faster-whisper-base', 'small': 'Systran/faster-whisper-small',
         'turbo': 'mobiuslabsgmbh/faster-whisper-large-v3-turbo', 'tiny.en': 'Systran/faster-whisper-tiny.en',
         'base.en': 'Systran/faster-whisper-base.en', 'small.en': 'Systran/faster-whisper-small.en'}
NEEDED = re.compile(r'^(config\.json|preprocessor_config\.json|model\.bin|tokenizer\.json|vocabulary\.(txt|json))$')
STORE_URL = 'https://apps.microsoft.com/detail/9N22473SPQ9L'      # Store-ID uit docs/MICROSOFT_STORE.md
GITHUB_URL = 'https://github.com/adminmossel/live-subtitles-less-RAM'
AUTHOR = 'Tygo Massalt'
BEAMS = {'fast': 1, 'better': 3, 'best': 5}        # zoekbreedte: meer = nauwkeuriger maar trager
SESSION = 100000      # 'hele sessie' = bewaren tot je de app sluit (of zelf wist)
KEEP_OPTIONS = [(0, 'Uit'), (1, '1 min'), (3, '3 min'), (10, '10 min'), (30, '30 min'), (SESSION, 'Hele sessie')]
MAX_ENTRIES = 5000
# RAM-besparing: meer threads/buffer = meer geheugen. 'idle' = seconden stilte waarna het model uit het geheugen gaat (laadt vanzelf terug).
RAM_MODES = {'normal': dict(threads=None, max_buf=MAX_BUF, trim_idle=8, idle=0),
             'eco':    dict(threads=2,    max_buf=8,       trim_idle=4, idle=0),
             'max':    dict(threads=1,    max_buf=6,       trim_idle=2, idle=180)}
MODEL_INFO = [
    ('tiny',    'Snel',          'tiny',  75,   'Minste vertraging, iets meer fouten'),
    ('base',    'Gebalanceerd',  'base',  145,  'Goede balans (aanbevolen)'),
    ('small',   'Precies',       'small', 480,  'Nauwkeuriger, vraagt meer van je pc'),
    ('turbo',   'Maximaal',      'turbo', 1600, 'Beste kwaliteit, erg zwaar voor je pc'),
    ('tiny.en', 'Engels - snel', 'tiny.en', 75, 'Alleen Engels, sneller voor Engels'),
    ('base.en', 'Engels - gebalanceerd', 'base.en', 145, 'Alleen Engels'),
    ('small.en','Engels - precies', 'small.en', 480, 'Alleen Engels'),
]
INFO = {k: dict(title=t, short=s, mb=mb, desc=d) for k, t, s, mb, d in MODEL_INFO}
MAIN_MODELS = ['tiny', 'base', 'small', 'turbo']
BAD = [r'^\W*$', r'^\[.*\]$', r'^\(.*\)$', r'thanks? for watching', r'^thank you\.?$',
       r'bedankt voor het (kijken|luisteren)', r'ondertitel', r'subtitles? by', r'amara\.org', r'^you\.?$']

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)

# ---------------------------------------------------------------- geheugen (RAM)
def ram_mb():
    """Hoeveel RAM dit programma nu gebruikt (werkset, zoals in Taakbeheer)."""
    try:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes as wt
            class PMC(ctypes.Structure):
                _fields_ = [('cb', wt.DWORD), ('PageFaultCount', wt.DWORD)] + [(n, ctypes.c_size_t) for n in (
                    'PeakWorkingSetSize', 'WorkingSetSize', 'QPP', 'QP', 'QPN', 'QN', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]
            k32 = ctypes.windll.kernel32; k32.GetCurrentProcess.restype = wt.HANDLE
            ps = ctypes.windll.psapi; ps.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC), wt.DWORD]
            pmc = PMC(); pmc.cb = ctypes.sizeof(pmc)
            ps.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
            return pmc.WorkingSetSize / 1e6
        return int([l for l in open('/proc/self/status') if l.startswith('VmRSS')][0].split()[1]) / 1024
    except Exception: return 0.0

def trim_memory():
    """Geeft ongebruikt geheugen terug aan Windows (na het laden, na stoppen en bij stilte)."""
    gc.collect()
    try:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes as wt
            k32 = ctypes.windll.kernel32; k32.GetCurrentProcess.restype = wt.HANDLE
            ctypes.windll.psapi.EmptyWorkingSet.argtypes = [wt.HANDLE]
            ctypes.windll.psapi.EmptyWorkingSet(k32.GetCurrentProcess())
        else:
            import ctypes; ctypes.CDLL('libc.so.6').malloc_trim(0)
    except Exception: pass

# ---------------------------------------------------------------- opslag van modellen
UA = {'User-Agent': 'LiveOndertitels/1.0'}

def model_dir(name): return MODELS_DIR / name

def dir_size(p):
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            fp = os.path.join(root, f)
            try:
                if not os.path.islink(fp): total += os.path.getsize(fp)
            except OSError: pass
    return total

def is_downloaded(name):
    d = model_dir(name)
    return (d / '.complete').exists() and (d / 'model.bin').exists()

def delete_model(name): shutil.rmtree(model_dir(name), ignore_errors=True)

def fetch_manifest(repo):
    req = urllib.request.Request(f'{HF_BASE}/api/models/{repo}?blobs=true', headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r: data = json.load(r)
    files = [(x['rfilename'], int(x.get('size') or 0)) for x in data.get('siblings', []) if NEEDED.match(x['rfilename'])]
    if not any(f == 'model.bin' for f, _ in files): raise RuntimeError('model.bin niet gevonden in ' + repo)
    return files

def _fetch(url, dst, size, on_bytes):
    """Downloadt een bestand naar een .part-bestand (met hervatten) en hernoemt het pas als het klopt."""
    part = dst.with_name(dst.name + '.part'); last = None
    for attempt in range(4):
        try:
            have = part.stat().st_size if part.exists() else 0
            if size and have > size: part.unlink(); have = 0
            if not (size and have == size):
                headers = dict(UA)
                if have: headers['Range'] = f'bytes={have}-'
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                    if have and getattr(r, 'status', 200) != 206: have = 0
                    with open(part, 'ab' if have else 'wb') as out:
                        got = have
                        while True:
                            chunk = r.read(1 << 20)
                            if not chunk: break
                            out.write(chunk); got += len(chunk); on_bytes(got)
            if size and part.stat().st_size != size: raise IOError('bestand onvolledig, opnieuw proberen')
            os.replace(part, dst); return
        except Exception as e:
            last = e; time.sleep(1 + attempt)
    raise last

def ensure_model(name, progress=lambda f: None):
    """Downloadt een model eenmalig naar MODELS_DIR (zonder extra bibliotheken). Doet niets als het er al is."""
    if is_downloaded(name): return
    repo = REPOS[name]; d = model_dir(name); d.mkdir(parents=True, exist_ok=True)
    files = fetch_manifest(repo)
    total = sum(sz for _, sz in files) or INFO.get(name, {}).get('mb', 150) * 1e6
    done = 0
    for fn, sz in files:
        dst = d / fn
        if dst.exists() and (not sz or dst.stat().st_size == sz): done += sz or dst.stat().st_size; continue
        _fetch(f'{HF_BASE}/{repo}/resolve/main/{fn}', dst, sz, lambda got, base=done: progress(min(0.99, (base + got) / total)))
        done += sz or dst.stat().st_size
    (d / '.complete').write_text(json.dumps(dict(files)), 'utf-8'); progress(1.0)

def resolve_model(key, english):
    """Bij Engels: gebruik het Engels-only model, maar alleen als je het al hebt, anders het gewone model dat je al hebt."""
    if english and key in ('tiny', 'base', 'small'):
        for cand in (key + '.en', key):
            if is_downloaded(cand): return cand
        return key + '.en'
    return key

def fmt_mb(b): return '< 1 MB' if b < 1e6 else (f'{b / 1e6:.0f} MB' if b < 1e9 else f'{b / 1e9:.1f} GB')

# --- modellen uit een vorige versie (HuggingFace-cache) overnemen, zodat er niets opnieuw gedownload wordt
def hf_cache_root():
    if os.environ.get('HF_HUB_CACHE'): return Path(os.environ['HF_HUB_CACHE'])
    if os.environ.get('HF_HOME'): return Path(os.environ['HF_HOME']) / 'hub'
    return Path.home() / '.cache' / 'huggingface' / 'hub'

def old_dir(name): return hf_cache_root() / ('models--' + REPOS[name].replace('/', '--'))

def old_snapshot(name):
    snaps = [p for p in (old_dir(name) / 'snapshots').glob('*') if p.is_dir()]
    return max(snaps, key=lambda p: p.stat().st_mtime) if snaps else None

def migrate_old(name):
    """Kopieert een oud gedownload model naar de eigen map. Geeft True als er iets is overgenomen."""
    if is_downloaded(name): return False
    snap = old_snapshot(name)
    if not snap: return False
    files = [p for p in snap.iterdir() if NEEDED.match(p.name)]
    names = {p.name for p in files}
    if not {'model.bin', 'config.json', 'tokenizer.json'} <= names or not any(n.startswith('vocabulary.') for n in names): return False
    d = model_dir(name); d.mkdir(parents=True, exist_ok=True)
    for p in files: shutil.copyfile(p, d / p.name)           # volgt symlinks, dus je krijgt echte bestanden
    (d / '.complete').write_text(json.dumps({p.name: p.stat().st_size for p in files}), 'utf-8'); return True

def old_total(): return sum(dir_size(old_dir(n)) for n in REPOS if old_dir(n).exists() and is_downloaded(n))
def purge_old():
    for n in REPOS:
        if old_dir(n).exists() and is_downloaded(n): shutil.rmtree(old_dir(n), ignore_errors=True)

# --- pip-cache (installatiebestanden die pip heeft bewaard)
def _pip(*args, timeout=60):
    if FROZEN: raise RuntimeError('pip bestaat niet in de geinstalleerde versie')   # voorkomt dat de app zichzelf opnieuw start
    return subprocess.run([sys.executable, '-m', 'pip', *args], capture_output=True, text=True, timeout=timeout,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
def pip_cache_size():
    try:
        p = Path(_pip('cache', 'dir').stdout.strip()); return dir_size(p) if p.exists() else 0
    except Exception: return 0
def purge_pip_cache():
    try: _pip('cache', 'purge')
    except Exception: pass

# --- eenmalig overbodige onderdelen uit de eigen omgeving van de app halen (geen .bat nodig)
SLIM_PKGS = ['av', 'onnxruntime', 'sympy', 'mpmath', 'hf-xet', 'huggingface-hub', 'protobuf', 'flatbuffers', 'coloredlogs',
             'humanfriendly', 'pyreadline3', 'requests', 'urllib3', 'certifi', 'charset-normalizer', 'idna', 'fsspec', 'filelock']
def slim_upgrade(pkgs=None):
    """Alleen binnen de eigen venv van de app (nooit in een andere Python). Geeft True als er is opgeruimd."""
    venv = BASE / 'runtime' / 'venv'; marker = BASE / 'runtime' / 'slim.ok'
    if FROZEN: return False
    try:
        if marker.exists() or not venv.exists(): return False
        if Path(sys.prefix).resolve() != venv.resolve(): return False
        _pip('uninstall', '-y', *(pkgs or SLIM_PKGS), timeout=300)
        marker.write_text('ok'); return True
    except Exception:
        log(traceback.format_exc()); return False

# --- transcript exporteren
def srt_time(sec):
    ms = int(round(max(0, sec) * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s_, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s_:02},{ms:03}'

def _who(e, fmt):
    return (insights.spk_name(e.get('spk'), fmt) + ': ') if e.get('spk') is not None else ''

def build_txt(entries, spk_fmt='Spreker {n}', only_marked=False):
    out = [f'Live Ondertitels · transcript · {time.strftime("%d-%m-%Y %H:%M")}', '']
    for e in entries:
        if only_marked and not e.get('mark'): continue
        out.append(f'[{time.strftime("%H:%M:%S", time.localtime(e["wall"]))}] ' + ('★ ' if e.get('mark') else '') + _who(e, spk_fmt) + e['text'])
        if e.get('tr'): out.append(f'           ↳ {e["tr"]}')
    return '\n'.join(out) + '\n'

def build_srt(entries, spk_fmt='Spreker {n}'):
    if not entries: return ''
    base = entries[0]['t0']; out = []
    for i, e in enumerate(entries):
        start = max(0.0, e['t0'] - base); end = max(e['t1'] - base, start + 1.0)
        if i + 1 < len(entries): end = min(end, max(start + 0.4, entries[i + 1]['t0'] - base - 0.05))
        out.append(f'{i + 1}\n{srt_time(start)} --> {srt_time(end)}\n{_who(e, spk_fmt)}{e["text"]}' + (f'\n{e["tr"]}' if e.get('tr') else '') + '\n')
    return '\n'.join(out)

# ---------------------------------------------------------------- geluid
class Loopback:
    """Vangt alles op wat je pc afspeelt (ook via oortjes) en levert 16 kHz mono."""
    def __init__(self, on_audio): self.on_audio = on_audio; self.pa = self.stream = None

    def start(self):
        import pyaudiowpatch as pa
        self.pa = pa.PyAudio()
        wasapi = self.pa.get_host_api_info_by_type(pa.paWASAPI)
        dev = self.pa.get_device_info_by_index(wasapi['defaultOutputDevice'])
        if not dev.get('isLoopbackDevice'):
            for lb in self.pa.get_loopback_device_info_generator():
                if dev['name'] in lb['name']: dev = lb; break
            else: raise RuntimeError('Geen loopback-apparaat gevonden voor je standaard-uitvoer.')
        rate, ch = int(dev['defaultSampleRate']), int(dev['maxInputChannels'])
        def cb(data, frames, t, status):
            a = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            if ch > 1: a = a.reshape(-1, ch).mean(axis=1)
            self.on_audio(to16k(a, rate)); return (None, pa.paContinue)
        self.stream = self.pa.open(format=pa.paInt16, channels=ch, rate=rate, input=True,
                                   input_device_index=dev['index'], frames_per_buffer=int(rate * 0.05),
                                   stream_callback=cb)
        log('loopback op', dev['name'], rate, 'Hz', ch, 'kanalen')

    def stop(self):
        try:
            if self.stream: self.stream.stop_stream(); self.stream.close()
            if self.pa: self.pa.terminate()
        except Exception: pass
        self.stream = self.pa = None

class MicCapture:
    """Vangt de standaard-microfoon op (16 kHz mono)."""
    def __init__(self, on_audio): self.on_audio = on_audio; self.pa = self.stream = None

    def start(self):
        import pyaudiowpatch as pa
        self.pa = pa.PyAudio()
        try:
            wasapi = self.pa.get_host_api_info_by_type(pa.paWASAPI)
            idx = wasapi['defaultInputDevice']
            if idx is None or idx < 0: raise RuntimeError('geen microfoon')
            dev = self.pa.get_device_info_by_index(idx)
            rate, ch = int(dev['defaultSampleRate']), max(1, int(dev['maxInputChannels']))
            def cb(data, frames, tm, status):
                a = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
                if ch > 1: a = a.reshape(-1, ch).mean(axis=1)
                self.on_audio(to16k(a, rate)); return (None, pa.paContinue)
            self.stream = self.pa.open(format=pa.paInt16, channels=ch, rate=rate, input=True, input_device_index=dev['index'],
                                       frames_per_buffer=int(rate * 0.05), stream_callback=cb)
            log('microfoon op', dev['name'], rate, 'Hz', ch, 'kanalen')
        except Exception:
            self.stop(); raise

    def stop(self):
        try:
            if self.stream: self.stream.stop_stream(); self.stream.close()
            if self.pa: self.pa.terminate()
        except Exception: pass
        self.stream = self.pa = None

class AudioInput:
    """Start systeemaudio, de microfoon of allebei (automatisch kiezen) volgens de gekozen modus."""
    def __init__(self, on_audio, mode='auto', prefer='system', on_switch=None):
        self.on_audio, self.mode, self.prefer, self.on_switch = on_audio, mode, prefer, on_switch
        self.sys = self.mic = self.sel = None; self.kind = None

    def start(self):
        """Geeft de bron die nu actief is: 'system' of 'mic'. Gooit een fout als er niets te openen is."""
        if self.mode == 'system':
            self.sys = Loopback(self.on_audio); self.sys.start(); self.kind = 'system'; return self.kind
        if self.mode == 'mic':
            self.mic = MicCapture(self.on_audio); self.mic.start(); self.kind = 'mic'; return self.kind
        self.sel = audio_select.AutoSelector(self.on_audio, prefer=self.prefer, on_switch=self._switched)
        errs = []
        for name, cls, kind in (('sys', Loopback, 'system'), ('mic', MicCapture, 'mic')):
            try:
                cap = cls(lambda a, k=kind: self.sel.feed(k, a)); cap.start(); setattr(self, name, cap)
            except Exception as e:
                errs.append(e); log('bron niet beschikbaar:', kind, e)
        if not self.sys and not self.mic: raise errs[0]
        if not self.mic: self.sel.active = 'system'
        elif not self.sys: self.sel.active = 'mic'
        self.kind = self.sel.active; return self.kind

    def _switched(self, kind):
        self.kind = kind
        if self.on_switch: self.on_switch(kind)

    def stop(self):
        for c in (self.sys, self.mic):
            if c: c.stop()
        self.sys = self.mic = self.sel = None

def to16k(a, rate):
    if rate == SR or len(a) == 0: return a
    if rate % SR == 0:
        k = rate // SR; n = len(a) // k * k
        return a[:n].reshape(-1, k).mean(axis=1)
    x = np.linspace(0, len(a) - 1, int(len(a) * SR / rate))
    return np.interp(x, np.arange(len(a)), a).astype(np.float32)

# ---------------------------------------------------------------- vertalen
GOOGLE_FIX = {'zh': 'zh-CN'}
def translate(text, src, tgt):
    """Gratis vertaling via Google Translate (alleen de tekst wordt verstuurd, geen audio)."""
    try:
        q = urllib.parse.urlencode({'client': 'gtx', 'sl': GOOGLE_FIX.get(src, src or 'auto'),
                                    'tl': GOOGLE_FIX.get(tgt, tgt), 'dt': 't', 'q': text})
        with urllib.request.urlopen('https://translate.googleapis.com/translate_a/single?' + q, timeout=4) as r:
            data = json.loads(r.read().decode('utf-8'))
        return ''.join(p[0] for p in data[0] if p and p[0]) or text
    except Exception as e:
        log('vertalen mislukt:', e); return text

# ---------------------------------------------------------------- herkenner
def add_cuda_dll_dirs():
    """Zoekt de (optionele) NVIDIA-bibliotheken die in de venv zijn geinstalleerd."""
    if os.name != 'nt': return
    import site, glob
    for sp in site.getsitepackages() + [site.getusersitepackages()]:
        for b in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')):
            try: os.add_dll_directory(b)
            except Exception: pass
            os.environ['PATH'] = b + os.pathsep + os.environ.get('PATH', '')

def install_stubs():
    """faster-whisper haalt bij het laden av (video), huggingface_hub (downloader) en onnxruntime binnen,
    terwijl wij die niet gebruiken. Lege vervangers besparen geheugen en ± 170 MB schijfruimte."""
    for n in ('av', 'huggingface_hub', 'onnxruntime'):
        if n not in sys.modules: sys.modules[n] = types.ModuleType(n)

def load_model(name, threads=None):
    """Geeft (model, 'GPU'|'CPU'). Laadt ALLEEN van schijf: er wordt hier nooit iets gedownload."""
    install_stubs(); add_cuda_dll_dirs()
    from faster_whisper import WhisperModel
    path = str(model_dir(name))
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:                       # alleen NVIDIA
            m = WhisperModel(path, device='cuda', compute_type='float16')
            list(m.transcribe(np.zeros(SR, np.float32), beam_size=1, language='en')[0])
            return m, 'GPU'
    except Exception as e:
        log('GPU niet gebruikt:', str(e)[:160])
    cores = os.cpu_count() or 4
    threads = threads or (6 if cores >= 12 else 4)                         # meer threads = meer geheugen, nauwelijks sneller
    return WhisperModel(path, device='cpu', compute_type='int8', cpu_threads=threads), 'CPU'

def norm(w): return re.sub(r'\W+', '', w.lower())

class HypothesisBuffer:
    """LocalAgreement-2: een woord wordt pas definitief als twee opeenvolgende herkenningen het eens zijn.
    Wat definitief is, verandert daarna nooit meer, dus de ondertitel springt niet terug."""
    def __init__(self): self.committed = []; self.buffer = []; self.new = []; self.last_t = 0.0

    def insert(self, words, offset):
        self.new = [(a + offset, b + offset, t) for a, b, t in words if a + offset > self.last_t - 0.1]
        if self.new and self.committed and abs(self.new[0][0] - self.last_t) < 1:
            for i in range(1, min(len(self.committed), len(self.new), 5) + 1):
                if [norm(x[2]) for x in self.committed[-i:]] == [norm(x[2]) for x in self.new[:i]]:
                    del self.new[:i]; break

    def flush(self):
        commit = []
        while self.new and self.buffer and norm(self.new[0][2]) == norm(self.buffer[0][2]):
            commit.append(self.new[0]); self.last_t = self.new[0][1]; self.buffer.pop(0); self.new.pop(0)
        self.buffer = self.new; self.new = []
        self.committed.extend(commit); self.committed = self.committed[-300:]
        return commit

    def complete(self):
        r = self.buffer; self.buffer = []
        if r: self.last_t = r[-1][1]; self.committed.extend(r)
        return r

class Recognizer(threading.Thread):
    def __init__(self, model, device, source, emit, profile=None, loader=None, diar=None, allowed=None, beam=1, vocab='', recheck=True, stable=True):
        super().__init__(daemon=True)
        self.model, self.device, self.source, self.emit = model, device, source, emit
        p = profile or RAM_MODES['normal']
        self.max_buf, self.trim_idle, self.unload_after = p['max_buf'], p['trim_idle'], p['idle']
        self.loader, self.diar, self.allowed = loader, diar, set(allowed or ALLOWED)
        self.paused = False
        self.recheck, self.stable, self.rechecks = bool(recheck), bool(stable), 0
        self.beam_pref, self.vocab = max(1, int(beam)), (vocab or '').strip()
        self.beam = max(3, self.beam_pref) if device == 'GPU' else self.beam_pref
        self.lock = threading.Lock(); self.audio = np.zeros(0, np.float32)
        self.offset = 0.0; self.total = 0; self.passed = 0; self.last_voice = 0; self.voiced = 0
        self.hyp = HypothesisBuffer(); self.pending = False; self.running = True
        self.lang = None if source == 'auto' else source        # vastgezette taal
        self.cand = None; self.cand_n = 0; self.low_conf = 0
        self.level = 0.0; self.last_ms = 400; self.trimmed = False

    def feed(self, a):                                  # aangeroepen door de audiothread
        if len(a) == 0 or self.paused: return
        r = float(np.sqrt(np.mean(a * a)))
        self.level = max(r, self.level * 0.85)
        with self.lock:
            self.audio = np.concatenate([self.audio, a]); self.total += len(a)
            if r > SILENCE_RMS: self.last_voice = self.total; self.voiced += len(a)

    def _detect(self, info, nwords, voiced_secs):
        """Automatische taalherkenning: alleen de talen uit de lijst, pas vastzetten als twee rondes het eens zijn."""
        probs = getattr(info, 'all_language_probs', None)
        if not probs or nwords < 2 or voiced_secs < 0.8: return
        allowed = [(l, p) for l, p in probs if l in self.allowed]
        if not allowed: return
        tot = sum(p for _, p in allowed) or 1.0
        best, p = max(allowed, key=lambda x: x[1])
        share = p / tot
        if share < 0.55: self.cand = None; self.cand_n = 0; return
        if best == self.cand: self.cand_n += 1
        else: self.cand, self.cand_n = best, 1
        # heel zeker: meteen vastzetten (geen extra rondes met dubbel rekenwerk); twijfel: twee rondes die het eens zijn
        if share >= 0.85 or self.cand_n >= 2:
            self.lang = best; log('taal vastgezet:', best, f'({share:.0%})')

    def _decode(self, audio, prompt, beam):
        kw = dict(language=self.lang, beam_size=beam, best_of=1, temperature=0.0,
                  condition_on_previous_text=False, initial_prompt=prompt or None, word_timestamps=True, vad_filter=False)
        if self.vocab: kw['hotwords'] = self.vocab                       # eigen woorden en namen die vaak misgaan
        try: segs, info = self.model.transcribe(audio, **kw)
        except TypeError:                                                  # oudere faster-whisper kent hotwords niet: gewoon zonder
            kw.pop('hotwords', None); segs, info = self.model.transcribe(audio, **kw)
        words, probs = [], []
        for sg in segs:
            if not quality.segment_ok(sg): continue
            for w in (sg.words or []):
                words.append((w.start, w.end, w.word)); probs.append(getattr(w, 'probability', 1.0))
        words, probs = quality.filter_words(words, probs)              # verzonnen tekst ("Muziek", "♪", credits) en herhalingslussen eruit
        if words and self.lang and not quality.script_ok(' '.join(w[2] for w in words), self.lang): words, probs = [], []   # verkeerd alfabet
        return words, probs, info

    def _transcribe(self, audio, prompt, voiced_secs):
        audio = quality.normalize_gain(audio)
        words, probs, info = self._decode(audio, prompt, self.beam)
        # snelle nacheck: alleen bij twijfel, alleen als er tijd voor is, en alleen overnemen als het echt zekerder is
        if self.recheck and self.beam < 5 and quality.doubtful(probs) and 0 < self.last_ms < 700:
            w2, p2, info2 = self._decode(audio, prompt, 5)
            if w2 and quality.mean(p2) > quality.mean(probs) + 0.02 and len(w2) >= 0.6 * len(words):
                words, probs, info = w2, p2, info2; self.rechecks += 1
        self.last_probs = probs
        decided = self.source != 'auto' or self.lang is not None
        if self.source == 'auto':
            if self.lang is None: self._detect(info, len(words), voiced_secs)
            elif probs:                                     # taal gewisseld? dan opnieuw bepalen
                self.low_conf = self.low_conf + 1 if sum(probs) / len(probs) < 0.45 else 0
                if self.low_conf >= 3: self.lang = None; self.cand = None; self.cand_n = 0; self.low_conf = 0
        return words, decided, probs

    def _pass(self):
        with self.lock:
            audio = self.audio.copy(); offset = self.offset; self.passed = self.total
            voiced_secs = self.voiced / SR
        prompt = ' '.join(w[2].strip() for w in self.hyp.committed if w[1] <= offset + 0.01)[-200:]
        t0 = time.time()
        words, decided, probs = self._transcribe(audio, prompt, voiced_secs)
        ms = int((time.time() - t0) * 1000); self.last_ms = ms
        if not decided:
            # taal nog niet zeker: alleen grijze voorlopige tekst, nog niets definitief maken
            self._send([], [(0, 0, w[2]) for w in words], ms, len(audio) / SR); return
        self.hyp.insert(words, offset)
        commit = self.hyp.flush()
        tent = self.hyp.buffer
        if self.stable: tent = quality.stable_prefix(tent, {round(w[0] + offset, 2): p for w, p in zip(words, probs)})
        self._send(commit, tent, ms, len(audio) / SR, spk=self._speaker(commit, audio, offset))
        secs = len(audio) / SR
        if secs > self.max_buf:                      # knip bij het einde van een definitieve zin
            inbuf = [w for w in self.hyp.committed if w[1] > offset]
            cut = None
            for w in reversed(inbuf):
                if re.search(r'[.!?…]$', w[2].strip()): cut = w[1]; break
            if cut is None and inbuf and secs > self.max_buf + 3: cut = inbuf[-1][1]
            if cut is not None: self._cut(cut)

    def _cut(self, t):
        with self.lock:
            k = int((t - self.offset) * SR)
            if 0 < k <= len(self.audio): self.audio = self.audio[k:]; self.offset = t

    def _speaker(self, words, audio, offset):
        """Welke spreker zegt deze woorden? Kijkt naar de laatste 1,2 tot 2,5 seconden geluid. None als sprekerherkenning uit staat."""
        if not self.diar or not words: return None
        try:
            end = words[-1][1]; start = max(offset, min(words[0][0], end - 1.2), end - 2.5)
            seg = audio[max(0, int((start - offset) * SR)):max(0, int((end - offset) * SR))]
            return self.diar.assign(seg)
        except Exception:
            log(traceback.format_exc()); return None

    def _send(self, commit, tent, ms, secs, final=False, spk=None):
        self.emit(('words', [(w[0], w[1], w[2].strip()) for w in commit], ' '.join(w[2].strip() for w in tent),
                   ms, secs, self.lang, final, spk))

    def _unload(self):
        """Model uit het geheugen halen tijdens lange stilte (RAM-modus 'extra zuinig'); het komt vanzelf terug bij spraak."""
        self.model = None; trim_memory(); self.emit(('status', t('status.model_sleeping'), 'info'))

    def _reload(self):
        if not self.loader: return False
        try:
            self.emit(('status', t('status.model_waking'), 'info'))
            model, device = self.loader()
            if model is None: raise RuntimeError('model niet geladen')
            self.model, self.device = model, device; self.beam = max(3, self.beam_pref) if self.device == 'GPU' else self.beam_pref
            self.emit(('status', t('status.live', device=self.device), 'ok')); return True
        except Exception:
            log(traceback.format_exc()); self.emit(('status', t('status.error_log'), 'err')); return False

    def run(self):
        while self.running:
            time.sleep(0.04)
            try:
                if self.paused: continue
                chunk = int(max(0.3, min(0.8, self.last_ms / 1000 * 0.9)) * SR)   # sneller ritme als je pc snel is
                with self.lock: total, voice = self.total, self.last_voice
                new, silent = total - self.passed, total - voice
                if voice > self.passed and new >= chunk:
                    if self.model is None and not self._reload(): time.sleep(1); continue
                    self.trimmed = False; self._pass(); self.pending = True
                elif self.pending and silent >= END_SILENCE:
                    if self.passed - voice < 0.6 * SR: self._pass()          # nog niet met stilte erna gehoord: bevestigen
                    rest = self.hyp.complete()                                 # einde zin: alles afronden
                    with self.lock: snap, snap_off = self.audio, self.offset
                    self._send(rest, [], 0, 0, True, spk=self._speaker(rest, snap, snap_off))
                    with self.lock: self.audio = np.zeros(0, np.float32); self.offset = self.total / SR; self.voiced = 0
                    self.pending = False
                if silent > 10 * SR and self.source == 'auto': self.lang = None; self.cand = None; self.cand_n = 0
                if not self.pending and silent > self.trim_idle * SR and not self.trimmed:  # lange stilte: geheugen teruggeven aan Windows
                    self.trimmed = True; trim_memory()
                if self.unload_after and self.model is not None and not self.pending and silent > self.unload_after * SR: self._unload()
                if not self.pending and silent > 2 * SR:                       # stilte: buffer klein houden
                    with self.lock:
                        if len(self.audio) > SR: self.audio = self.audio[-SR:]; self.offset = (self.total - len(self.audio)) / SR
                        self.voiced = 0
            except Exception:
                log(traceback.format_exc()); self.emit(('status', t('status.error_log'), 'err'))

class Translator(threading.Thread):
    """Vertaalt op de achtergrond, alleen de laatste tekst telt (nooit een achterstand)."""
    def __init__(self, target, emit):
        super().__init__(daemon=True); self.target_for = target if callable(target) else (lambda src: target); self.emit = emit
        self.ev = threading.Event(); self.req = None; self.running = True; self.last = None
    def ask(self, text, src): self.req = (text, src); self.ev.set()
    def run(self):
        while self.running:
            self.ev.wait(); self.ev.clear()
            req, self.req = self.req, None
            if not req or req == self.last: continue
            self.last = req; text, src = req
            tgt = self.target_for(src)
            out = text if (not tgt or src == tgt) else translate(text, src, tgt)
            self.emit(('translated', out))
            time.sleep(0.25)

# ---------------------------------------------------------------- interface
import copy
import uikit as ui
from uikit import BG, SIDE, CARD, CARD2, LINE, FG, MUTED, FAINT, ACC, ACC_D, ACC_SOFT, GOOD, WARN, ERR

SPK_COLORS = ['#7dd3fc', '#fcd34d', '#86efac', '#f9a8d4', '#c4b5fd', '#fdba74']      # op de donkere ondertitelbalk
SPK_DARK = ['#0b6bcb', '#b45309', '#15803d', '#be185d', '#6d28d9', '#c2410c']        # in het lichte transcript
KEY = '#010101'                       # deze kleur wordt doorzichtig bij "alleen tekst"
FONT_CHOICES = ['Segoe UI Semibold', 'Segoe UI', 'Arial', 'Calibri', 'Verdana', 'Tahoma', 'Trebuchet MS', 'Georgia', 'Consolas', 'Comic Sans MS']
PRESETS = {
    'classic':   dict(fg='#ffffff', fg_tent='#9a9ab4', bg='#0c0c12', opacity=0.92, no_bg=False),
    'yellow':    dict(fg='#ffe14d', fg_tent='#b8a640', bg='#000000', opacity=0.9, no_bg=False),
    'contrast':  dict(fg='#000000', fg_tent='#555555', bg='#ffffff', opacity=0.95, no_bg=False),
    'text_only': dict(fg='#ffffff', fg_tent='#bdbdd0', bg='#000000', opacity=1.0, no_bg=True),
    'game':      dict(fg='#e8f4ff', fg_tent='#8aa0b5', bg='#06101a', opacity=0.6, no_bg=False),
}
DEFAULTS = dict(
    ui_lang=None, src_lang='auto', tgt_lang='none', two_way=False, pair_a='nl', pair_b='en',
    model='base', keep=3, wipe_on_stop=False, cx=None, by=None, size='Normaal',
    font_family='Segoe UI Semibold', font_size=None, bold=False, fg='#ffffff', fg_tent='#9a9ab4', bg='#0c0c12', opacity=0.92,
    no_bg=False, width_pct=68, lines=3, align='center', ov_topmost=True, win_topmost=False, click_through=False,
    audio_mode='system', audio_last='system', cfg_ver=2, speakers=False, max_speakers=3, spk_sens=1.0, auto_summary=True,
    ram_mode='normal', accuracy='fast', vocab='', recheck=True, stable_view=True, tidy_text=True, hotkeys_on=True, hotkeys=dict(hotkeys.DEFAULTS))
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


def sanitize(cfg):
    """Zorgt dat een (oude of handmatig bewerkte) instellingenmap altijd geldige waarden heeft."""
    d = DEFAULTS
    def num(k, lo, hi, cast=float):
        try: cfg[k] = cast(min(hi, max(lo, float(cfg[k]))))
        except Exception: cfg[k] = d[k]
    if cfg.get('ui_lang') not in ('nl', 'en'): cfg['ui_lang'] = None
    for k in ('src_lang', 'pair_a', 'pair_b'):
        if cfg.get(k) not in LANG_CODES + ['auto']: cfg[k] = d[k]
    if cfg.get('tgt_lang') not in LANG_CODES + ['none']: cfg['tgt_lang'] = 'none'
    if cfg.get('model') not in MAIN_MODELS: cfg['model'] = 'base'
    if cfg.get('keep') not in [v for v, _ in KEEP_OPTIONS]: cfg['keep'] = 3
    if cfg.get('size') not in SIZES: cfg['size'] = 'Normaal'
    if cfg.get('font_size') is None: cfg['font_size'] = int(SIZES[cfg['size']] * 0.7)
    num('font_size', 10, 90, int); num('opacity', 0.2, 1.0); num('width_pct', 30, 95, int); num('lines', 1, 3, int)
    num('max_speakers', 2, 6, int); num('spk_sens', 0.5, 2.0)
    for k in ('fg', 'fg_tent', 'bg'):
        if not (isinstance(cfg.get(k), str) and HEX.match(cfg[k])): cfg[k] = d[k]
    if cfg.get('align') not in ('left', 'center', 'right'): cfg['align'] = 'center'
    if cfg.get('audio_mode') not in ('auto', 'system', 'mic'): cfg['audio_mode'] = 'system'
    if cfg.get('audio_last') not in ('system', 'mic'): cfg['audio_last'] = 'system'
    if cfg.get('ram_mode') not in RAM_MODES: cfg['ram_mode'] = 'normal'
    if cfg.get('accuracy') not in BEAMS: cfg['accuracy'] = 'fast'
    cfg['vocab'] = re.sub(r'[,;\s]+', ' ', str(cfg.get('vocab') or '')).strip()[:200]
    for k in ('two_way', 'wipe_on_stop', 'bold', 'no_bg', 'ov_topmost', 'win_topmost', 'click_through', 'speakers', 'auto_summary', 'tidy_text', 'recheck', 'stable_view', 'hotkeys_on'):
        cfg[k] = bool(cfg.get(k, d[k]))
    hk = dict(hotkeys.DEFAULTS)
    if isinstance(cfg.get('hotkeys'), dict): hk.update({k: v for k, v in cfg['hotkeys'].items() if k in hk and isinstance(v, str)})
    cfg['hotkeys'] = hk; cfg['cfg_ver'] = 2
    return cfg


def load_cfg(path=None):
    """Leest de instellingen en neemt die van een oudere versie over (taalnamen -> taalcodes), zodat er niets kwijtraakt."""
    cfg = copy.deepcopy(DEFAULTS)
    try: stored = json.loads(Path(path or CONFIG).read_text('utf-8'))
    except Exception: stored = {}
    if isinstance(stored, dict):
        if 'src_lang' not in stored and 'source' in stored: stored['src_lang'] = LANGS.get(stored['source'], 'auto')
        if 'tgt_lang' not in stored and 'target' in stored: stored['tgt_lang'] = TARGETS.get(stored['target'], 'none')
        stored.pop('source', None); stored.pop('target', None)
        if stored.get('cfg_ver', 1) < 2:                      # 1.1-testversie bewaarde 'automatisch' als standaard: terug naar pc-geluid
            stored['audio_mode'] = 'system'; stored['audio_last'] = 'system'
        cfg.update(stored)
    return sanitize(cfg)


def guess_lang():
    try:
        import locale
        return 'nl' if (locale.getlocale()[0] or '').lower().startswith(('nl', 'dutch')) else 'en'
    except Exception: return 'en'


def ask_language(root, default):
    """Eerste keer openen: kies Nederlands of English. Geeft 'nl' of 'en'."""
    import tkinter as tk
    from tkinter import ttk
    ui.setup_theme(root)
    res = {'v': default}
    dlg = tk.Toplevel(root); dlg.title('Live Ondertitels'); dlg.resizable(False, False)
    try: dlg.iconbitmap(str(BASE / 'icon.ico'))
    except Exception: pass
    box = ttk.Frame(dlg, padding=30); box.pack()
    ui.label(box, 'Kies je taal  ·  Choose your language', 12, FG, True).pack(pady=(0, 16))
    def pick(v): res['v'] = v; dlg.destroy()
    row = ttk.Frame(box); row.pack()
    ttk.Button(row, text='Nederlands', style='Big.TButton', command=lambda: pick('nl')).pack(side='left', padx=8)
    ttk.Button(row, text='English', style='Big.TButton', command=lambda: pick('en')).pack(side='left', padx=8)
    dlg.protocol('WM_DELETE_WINDOW', lambda: pick(default))
    dlg.update_idletasks()
    w, h = dlg.winfo_reqwidth(), dlg.winfo_reqheight()
    dlg.geometry(f'+{(dlg.winfo_screenwidth() - w) // 2}+{(dlg.winfo_screenheight() - h) // 3}')
    dlg.lift(); dlg.focus_force()
    try: dlg.grab_set()
    except Exception: pass
    root.wait_window(dlg)
    return res['v']

# --- Windows-details van het zwevende venster (veilig: zonder Windows gebeurt er niets)
GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = -20, 0x20, 0x08000000, 0x80

def _hwnd(w):
    try:
        import ctypes
        return ctypes.windll.user32.GetParent(w.winfo_id()) or w.winfo_id()
    except Exception: return 0

def win_exstyle(w, add=0, remove=0):
    if os.name != 'nt': return
    try:
        import ctypes
        u = ctypes.windll.user32; h = _hwnd(w)
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t; u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t; u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        cur = u.GetWindowLongPtrW(h, GWL_EXSTYLE)
        u.SetWindowLongPtrW(h, GWL_EXSTYLE, (cur | add) & ~remove)
    except Exception: log(traceback.format_exc())

def win_topmost(w):
    """Zet het venster opnieuw bovenaan, zonder de focus te stelen van je game of vergadering."""
    if os.name != 'nt': return
    try:
        import ctypes
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(_hwnd(w)), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013)   # NOSIZE | NOMOVE | NOACTIVATE
    except Exception: pass


class App:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk, self.root = tk, ttk, root
        self.cfg = load_cfg()
        if self.cfg['ui_lang'] is None:                      # eerste keer openen: kies de taal van de app
            root.withdraw(); self.cfg['ui_lang'] = ask_language(root, guess_lang()); root.deiconify(); self.save()
        set_lang(self.cfg['ui_lang'])
        self.q = queue.Queue(); self.rec = self.audio_in = self.tr = None; self.running = False; self.hide_job = None
        self.target = 'none'; self.two_way = False; self.pair = ('nl', 'en'); self._ms_hist = []; self._advised = False; self.device = ''; self.busy = False; self.paused = False; self.hidden = False
        self.done = []; self.cur = []; self.tent = ''; self.cur_spk = None; self.sent_spk = None; self.downloaded = {}; self.dl_threads = set()
        self.hist = []; self.sent = []; self.tab = 'live'; self.tick = 0; self.hist_ver = 0; self._hist_sig = None; self.eid = 0
        self.summary_text = ''; self.audio_kind = None; self.hk_state = {}; self.hk = hotkeys.HotkeyManager(lambda a: self.q.put(('hotkey', a)))
        root.title('Live Ondertitels')
        root.minsize(760, 560)
        w, h = 900, 720
        root.geometry(f'{w}x{h}+{max(0, (root.winfo_screenwidth() - w) // 2)}+{max(0, (root.winfo_screenheight() - h) // 3)}')
        try: root.iconbitmap(str(BASE / 'icon.ico'))
        except Exception:
            try: self.icon_img = tk.PhotoImage(file=str(BASE / 'icon.png')); root.iconphoto(True, self.icon_img)
            except Exception: pass
        self._style(); self._overlay(); self._build()
        root.attributes('-topmost', bool(self.cfg['win_topmost']))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.apply_hotkeys()
        root.after(60, self.poll)
        threading.Thread(target=self.startup, daemon=True).start()

    # ---------- stijl en hulpjes
    def _style(self): ui.setup_theme(self.root)

    def label(self, parent, text, size=9, color=MUTED, bold=False, bg=None, **kw): return ui.label(parent, text, size, color, bold, **kw)

    def card(self, parent, title=None, desc=None):
        """Een groepje bij elkaar horende instellingen met een kop."""
        c = self.ttk.LabelFrame(parent, text=title or '', padding=(14, 8, 14, 12)); c.pack(fill='x', pady=(0, 10))
        if desc: self.label(c, desc, 9, MUTED, wraplength=640, justify='left').pack(anchor='w', pady=(0, 8))
        return c

    def hint(self, parent, text='', pady=(8, 0)):
        l = self.label(parent, text, 9, MUTED, wraplength=640, justify='left'); l.pack(anchor='w', pady=pady); return l

    def form_row(self, parent, title, make, stretch=False, pady=4):
        r = self.ttk.Frame(parent); r.pack(fill='x', pady=pady)
        self.label(r, title, 10, FG, width=24, anchor='w').pack(side='left')
        w = make(r); w.pack(side='left', **({'fill': 'x', 'expand': True} if stretch else {})); return w

    def toggle_row(self, parent, text, desc, key, command=None):
        r = self.ttk.Frame(parent); r.pack(fill='x', pady=4)
        sw = ui.Check(r, text, self.cfg[key], lambda v, k=key, cmd=command: (self.changed(k, v), cmd(v) if cmd else None)); sw.pack(anchor='w')
        if desc: self.label(r, desc, 9, MUTED, wraplength=620, justify='left').pack(anchor='w', padx=(24, 0))
        return sw

    def combo(self, parent, values, current, command, width=24):
        v = self.tk.StringVar(value=current)
        cb = self.ttk.Combobox(parent, textvariable=v, values=values, state='readonly', width=width)
        cb.bind('<<ComboboxSelected>>', lambda e: command(v.get())); return cb, v

    # ---------- opbouw: tabbladen
    TABS = ('live', 'look', 'transcript', 'summary', 'settings')

    def _build(self):
        tk, ttk = self.tk, self.ttk
        if getattr(self, 'shell', None): self.shell.destroy()
        self.shell = ttk.Frame(self.root); self.shell.pack(fill='both', expand=True)
        bar = ttk.Frame(self.shell, padding=(12, 5)); bar.pack(side='bottom', fill='x')
        self.chip = ui.label(bar, '●  ' + t('chip.stopped'), 9, MUTED, True); self.chip.pack(side='left')
        self.side_ram = ui.label(bar, '', 9, MUTED); self.side_ram.pack(side='right')
        ui.label(bar, t('ver', v=VERSION), 9, FAINT).pack(side='right', padx=14)
        head = ttk.Frame(self.shell, padding=(18, 14, 18, 2)); head.pack(side='top', fill='x')
        try: self.logo = tk.PhotoImage(file=str(BASE / 'icon.png')).subsample(5, 5); ttk.Label(head, image=self.logo).pack(side='left', padx=(0, 12))
        except Exception: pass
        titles = ttk.Frame(head); titles.pack(side='left')
        ui.label(titles, 'Live Ondertitels', 17, FG, True).pack(anchor='w'); ui.label(titles, t('tagline'), 9, MUTED).pack(anchor='w')
        self.nb = ttk.Notebook(self.shell); self.nb.pack(fill='both', expand=True, padx=12, pady=(10, 0))
        self.pages = {}
        for k in self.TABS:
            if k in ('live', 'look', 'settings'):
                sf = ui.ScrollFrame(self.nb); self.pages[k] = sf
                body = ttk.Frame(sf.body, padding=(14, 12)); body.pack(fill='both', expand=True)
            else:
                body = ttk.Frame(self.nb, padding=(14, 12)); self.pages[k] = body
            setattr(self, 'body_' + k, body); self.nb.add(self.pages[k], text=t('nav.' + k))
        self.var_two = tk.BooleanVar(value=self.cfg['two_way'])
        self._p_live(self.body_live); self._p_look(self.body_look); self._p_transcript(self.body_transcript); self._p_summary(self.body_summary)
        self._p_settings(self.body_settings)
        self.nb.bind('<<NotebookTabChanged>>', lambda e: self._tab_changed())
        self.apply_style()
        self.show_tab(self.tab if self.tab in self.TABS else 'live')
        if self.running: self._sync_running_ui()

    def show_tab(self, k):
        self.nb.select(self.pages[k]); self._tab_changed()

    def _tab_changed(self):
        k = self.TABS[self.nb.index('current')]; self.tab = k
        if k == 'settings': threading.Thread(target=self.refresh_storage, daemon=True).start()
        if k == 'transcript': self.render_hist(force=True)
        if k == 'summary': self.render_summary()

    # --- tabblad: ondertitels (start, taal, bron, kwaliteit)
    def _p_live(self, p):
        ttk = self.ttk
        top = ttk.Frame(p, padding=14, relief='solid', borderwidth=1); top.pack(fill='x', pady=(0, 10))
        row = ttk.Frame(top); row.pack(fill='x')
        self.btn = ui.AccentButton(row, t('btn.start'), self.toggle); self.btn.pack(side='left')
        txt = ttk.Frame(row); txt.pack(side='left', fill='x', expand=True, padx=16)
        self.hero = ui.label(txt, t('hero.ready'), 12, FG, True); self.hero.pack(anchor='w')
        self.status = ui.label(txt, t('status.ready'), 9, MUTED, wraplength=520, justify='left'); self.status.pack(anchor='w')
        self.meter = ttk.Progressbar(top, maximum=100); self.meter.pack(fill='x', pady=(12, 0))
        r = ttk.Frame(p); r.pack(fill='x', pady=(0, 12))
        self.btn_pause = ui.Button(r, t('btn.pause'), self.toggle_pause); self.btn_pause.pack(side='left')
        self.btn_hide = ui.Button(r, t('btn.hide'), self.toggle_hide); self.btn_hide.pack(side='left', padx=8)
        self.stats = ui.label(r, '', 9, MUTED); self.stats.pack(side='right')
        self._sync_buttons()
        c = self.card(p, t('card.language'))
        self.lang_box = ttk.Frame(c); self.lang_box.pack(fill='x'); self.combos = []; self._lang_rows()
        c = self.card(p, t('card.audio'))
        self.audio_seg = ui.Choice(c, [('system', t('audio.system')), ('mic', t('audio.mic')), ('auto', t('audio.auto'))], lambda v: self.changed('audio_mode', v), vertical=True)
        self.audio_seg.frame.pack(fill='x'); self.audio_seg.set(self.cfg['audio_mode'])
        self.audio_lbl = self.hint(c, t('audio.remembered', src=t('audio.k_' + self.cfg['audio_last'])))
        c = self.card(p, t('card.quality'))
        self.model_seg = ui.Choice(c, [(k, t('model.' + k)) for k in MAIN_MODELS], lambda v: self.changed('model', v))
        self.model_seg.frame.pack(fill='x'); self.model_seg.set(self.cfg['model'])
        self.model_hint = self.hint(c); self.update_hint()
        self.form_row(c, t('acc.label'), lambda r: self._acc_choice(r), pady=(10, 2))
        self.hint(c, t('acc.hint'), pady=(0, 0))
        def vocab_row(r):
            self.vocab_var = self.tk.StringVar(value=self.cfg['vocab']); en = self.ttk.Entry(r, textvariable=self.vocab_var, width=44)
            for ev in ('<FocusOut>', '<Return>'): en.bind(ev, lambda e: self.changed('vocab', re.sub(r'[,;\s]+', ' ', self.vocab_var.get()).strip()[:200]))
            return en
        self.form_row(c, t('vocab.label'), vocab_row, pady=(10, 2)); self.hint(c, t('vocab.hint'), pady=(0, 0))
        self.toggle_row(c, t('opt.recheck'), t('opt.recheck_desc'), 'recheck')
        self.toggle_row(c, t('opt.stable'), t('opt.stable_desc'), 'stable_view')
        c = self.card(p, t('card.display'))
        self.size_seg = ui.Choice(c, [(k, t('size.' + k)) for k in SIZES], self.quick_size)
        self.size_seg.frame.pack(fill='x'); self.size_seg.set(self.cfg['size'] if int(SIZES[self.cfg['size']] * 0.7) == self.cfg['font_size'] else None)
        self.hint(c, t('hint.drag') + '  ' + t('hint.design'))
        self.toggle_row(c, t('opt.speakers'), t('opt.speakers_desc'), 'speakers', self.set_speakers)
        self.hk_hint = self.hint(c, t('hint.hotkeys', **self.hk_names()), pady=(8, 0))

    def _acc_choice(self, parent):
        self.acc_seg = ui.Choice(parent, [(k, t('acc.' + k)) for k in BEAMS], lambda v: self.changed('accuracy', v)); self.acc_seg.set(self.cfg['accuracy'])
        return self.acc_seg.frame

    def hk_names(self): return {k: self.cfg['hotkeys'][k] for k in hotkeys.DEFAULTS}

    def _lang_rows(self):
        ttk = self.ttk
        for w in self.lang_box.winfo_children(): w.destroy()
        self.combos = []
        two = self.cfg['two_way']; names = lang_names(); codes = {v: k for k, v in names.items()}
        auto, off = t('lang.auto'), t('lang.off')
        def row(title, values, cur, cmd):
            r = ttk.Frame(self.lang_box); r.pack(fill='x', pady=3)
            self.label(r, title, 10, FG, width=24, anchor='w').pack(side='left')
            cb, v = self.combo(r, values, cur, cmd, 26); cb.pack(side='left'); self.combos.append(cb); return r, cb
        _, self.cb_src = row(t('lang.spoken'), [auto] + [names[c] for c in LANG_CODES], auto if (two or self.cfg['src_lang'] == 'auto') else names[self.cfg['src_lang']],
                             lambda s: self.changed('src_lang', 'auto' if s == auto else codes[s]))
        r2, self.cb_tgt = row(t('lang.translate_to'), ([] if two else [off]) + [names[c] for c in LANG_CODES],
                              names[self.cfg['tgt_lang']] if self.cfg['tgt_lang'] != 'none' else (off if not two else names['en']),
                              lambda s: self.changed('tgt_lang', 'none' if s == off else codes[s]))
        self.btn_swap = ui.Button(r2, '⇄  ' + t('btn.swap'), self.swap_langs); self.btn_swap.pack(side='left', padx=10)
        self.chk_two = ttk.Checkbutton(self.lang_box, text=t('mode.two_check'), variable=self.var_two, command=self.set_two_way); self.chk_two.pack(anchor='w', pady=(6, 0))
        if two:
            row(t('lang.back'), [names[c] for c in LANG_CODES], names[self.cfg['pair_a']], lambda s: self.changed('pair_a', codes[s]))
        self.hint(self.lang_box, t('lang.two_desc') if two else t('hint.lang_tip'))
        self._lock_combos(self.running)

    def _lock_combos(self, on):
        for c in self.combos: c.configure(state='disabled' if on else 'readonly')
        if getattr(self, 'cb_src', None) and self.cfg['two_way']: self.cb_src.configure(state='disabled')     # bij twee richtingen is het altijd automatisch
        for w in (getattr(self, 'btn_swap', None), getattr(self, 'chk_two', None)):
            if w is not None: w.state(['disabled'] if on else ['!disabled'])

    def set_two_way(self):
        if self.running: self.var_two.set(self.cfg['two_way']); return
        on = self.var_two.get(); self.cfg['two_way'] = on
        if on:
            if self.cfg['tgt_lang'] == 'none': self.cfg['tgt_lang'] = 'en' if self.cfg['pair_a'] != 'en' else 'nl'
            if self.cfg['tgt_lang'] == self.cfg['pair_a']: self.cfg['pair_a'] = 'nl' if self.cfg['tgt_lang'] != 'nl' else 'en'
        self.save(); self._lang_rows()

    def swap_langs(self):
        if self.running: return
        c = self.cfg
        if c['two_way']: c['pair_a'], c['tgt_lang'] = c['tgt_lang'], c['pair_a']
        elif c['src_lang'] == 'auto' or c['tgt_lang'] == 'none': self.set_status(t('lang.swap_need')); return
        else: c['src_lang'], c['tgt_lang'] = c['tgt_lang'], c['src_lang']
        self.save(); self._lang_rows()

    def quick_size(self, k):
        self.cfg['size'] = k; self.cfg['font_size'] = int(SIZES[k] * 0.7); self.save(); self.apply_style(); self._sync_look()

    # --- tabblad: uiterlijk (ondertitelontwerper)
    def _p_look(self, p):
        tk, ttk = self.tk, self.ttk
        c = self.card(p, t('card.preview'))
        self.prev_box = tk.Frame(c, bg='#808080', padx=20, pady=22); self.prev_box.pack(fill='x')
        self.prev = tk.Label(self.prev_box, text=t('look.sample'), wraplength=560, justify='center', padx=16, pady=8); self.prev.pack()
        r = ttk.Frame(c); r.pack(fill='x', pady=(10, 0))
        ui.Button(r, t('btn.test'), self.show_test).pack(side='left')
        r = ttk.Frame(c); r.pack(fill='x', pady=(8, 0)); self.label(r, t('card.presets') + ':', 10, FG).pack(side='left', padx=(0, 8))
        for k in PRESETS: ui.Button(r, t('preset.' + k), lambda k=k: self.apply_preset(k)).pack(side='left', padx=(0, 6))
        installed = set()
        try:
            import tkinter.font as tkfont; installed = set(tkfont.families(self.root))
        except Exception: pass
        fams = [f for f in FONT_CHOICES if f in installed] or FONT_CHOICES
        if self.cfg['font_family'] not in fams: fams = [self.cfg['font_family']] + fams
        self.look = {}
        c = self.card(p, t('card.text'))
        self.look['font_family'] = self.form_row(c, t('look.font'), lambda r: self.combo(r, fams, self.cfg['font_family'], lambda s: self.set_look('font_family', s), 28)[0])
        self.look['font_size'] = self.form_row(c, t('look.size'), lambda r: ui.Slider(r, 12, 72, self.cfg['font_size'], lambda x: self.set_look('font_size', int(x)), '{:.0f} pt'), True)
        self.look['bold'] = self.form_row(c, t('look.bold'), lambda r: ui.Check(r, '', self.cfg['bold'], lambda v: self.set_look('bold', v)))
        self.look['fg'] = self.form_row(c, t('look.fg'), lambda r: ui.Swatch(r, self.cfg['fg'], lambda c_: self.set_look('fg', c_), t('btn.choose')))
        self.look['fg_tent'] = self.form_row(c, t('look.fg_tent'), lambda r: ui.Swatch(r, self.cfg['fg_tent'], lambda c_: self.set_look('fg_tent', c_), t('btn.choose')))
        self.look['align'] = self.form_row(c, t('look.align'), lambda r: self._seg_in(r, [('left', t('align.left')), ('center', t('align.center')), ('right', t('align.right'))], self.cfg['align'], lambda v: self.set_look('align', v)))
        c = self.card(p, t('card.bar'))
        self.look['bg'] = self.form_row(c, t('look.bg'), lambda r: ui.Swatch(r, self.cfg['bg'], lambda c_: self.set_look('bg', c_), t('btn.choose')))
        self.look['opacity'] = self.form_row(c, t('look.opacity'), lambda r: ui.Slider(r, 20, 100, int(self.cfg['opacity'] * 100), lambda x: self.set_look('opacity', x / 100), '{:.0f}%'), True)
        self.look['width_pct'] = self.form_row(c, t('look.width'), lambda r: ui.Slider(r, 30, 95, self.cfg['width_pct'], lambda x: self.set_look('width_pct', int(x)), '{:.0f}%'), True)
        self.look['lines'] = self.form_row(c, t('look.lines'), lambda r: self._seg_in(r, [(1, '1'), (2, '2'), (3, '3')], self.cfg['lines'], lambda v: self.set_look('lines', v)))
        self.sw_no_bg = self.toggle_row(c, t('look.no_bg'), t('look.no_bg_desc'), 'no_bg', lambda v: self.apply_style())
        c = self.card(p, t('card.position'))
        r = ttk.Frame(c); r.pack(fill='x')
        for k in ('top', 'middle', 'bottom'): ui.Button(r, t('pos.' + k), lambda k=k: self.set_position(k)).pack(side='left', padx=(0, 8))
        self.hint(c, t('hint.drag'))
        self.toggle_row(c, t('opt.click_through'), t('opt.click_through_desc'), 'click_through', lambda v: self.apply_clickthrough())
        self.toggle_row(c, t('opt.topmost'), t('opt.topmost_desc'), 'ov_topmost', lambda v: self.apply_topmost())

    def _seg_in(self, parent, options, current, cmd):
        s = ui.Choice(parent, options, cmd); s.set(current); return s.frame

    def _sync_look(self):
        sl = self.look.get('font_size')
        if sl: sl.set(self.cfg['font_size'])
        self.size_seg.set(self.cfg['size'] if int(SIZES[self.cfg['size']] * 0.7) == self.cfg['font_size'] else None)

    def set_look(self, k, v):
        self.cfg[k] = v; self.save(); self.apply_style()
        if k == 'font_size': self._sync_look()

    def apply_preset(self, name):
        self.cfg.update(PRESETS[name]); self.save(); self.apply_style()
        for k in ('fg', 'fg_tent', 'bg'): self.look[k].set(self.cfg[k])
        self.look['opacity'].set(int(self.cfg['opacity'] * 100)); self.sw_no_bg.set(self.cfg['no_bg'])
        self.show_test()

    def set_position(self, where):
        self.cfg['cx'] = None
        sh = self.root.winfo_screenheight()
        self.cfg['by'] = None if where == 'bottom' else int(sh * (0.1 if where == 'top' else 0.55)) + (0 if where == 'middle' else 120)
        self.save()
        if self.ov.winfo_viewable(): self.place_overlay()

    # --- tabblad: transcript
    def _p_transcript(self, p):
        tk, ttk = self.tk, self.ttk
        top = ttk.Frame(p); top.pack(fill='x')
        self.label(top, t('card.keep') + ':', 10, FG, True).pack(side='left', padx=(0, 10))
        self.keep_seg = ui.Choice(top, [(v, self.keep_label(v)) for v, _ in KEEP_OPTIONS], self.set_keep); self.keep_seg.frame.pack(side='left'); self.keep_seg.set(self.cfg['keep'])
        self.keep_hint = self.hint(p, '', pady=(4, 0))
        self.wipe_var = tk.BooleanVar(value=self.cfg['wipe_on_stop'])
        ttk.Checkbutton(p, text=t('opt.wipe'), variable=self.wipe_var, command=lambda: self.changed('wipe_on_stop', self.wipe_var.get())).pack(anchor='w', pady=(4, 8))
        bar = ttk.Frame(p); bar.pack(fill='x', pady=(0, 6))
        self.label(bar, t('search.hint') + ':', 10, FG).pack(side='left', padx=(0, 8))
        self.search_var = tk.StringVar(); self.search_var.trace_add('write', lambda *a: self.render_hist(force=True))
        ttk.Entry(bar, textvariable=self.search_var).pack(side='left', fill='x', expand=True)
        box = ttk.Frame(p); box.pack(fill='both', expand=True)
        self.hist_txt = tk.Text(box, height=12, width=52, bg='#ffffff', fg=FG, relief='solid', bd=1, highlightthickness=0, wrap='word', padx=10, pady=8,
                                font=ui.font(10), state='disabled', cursor='arrow', spacing3=4)
        self.hist_txt.tag_configure('time', foreground=MUTED, font=ui.font(8)); self.hist_txt.tag_configure('tr', foreground='#4338ca')
        self.hist_txt.tag_configure('hit', background='#fde68a', foreground='#000000'); self.hist_txt.tag_configure('star_on', foreground='#d97706', font=ui.font(11))
        self.hist_txt.tag_configure('star_off', foreground='#9ca3af', font=ui.font(11)); self.hist_txt.tag_configure('marked', background='#fef3c7')
        for i, col in enumerate(SPK_DARK): self.hist_txt.tag_configure(f'spk{i}', foreground=col, font=ui.font(9, True))
        sb = ttk.Scrollbar(box, command=self.hist_txt.yview); self.hist_txt.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y'); self.hist_txt.pack(side='left', fill='both', expand=True)
        r = ttk.Frame(p); r.pack(fill='x', pady=(8, 0))
        ui.Button(r, t('btn.copy'), self.copy_hist).pack(side='left')
        ui.Button(r, t('btn.copy_marked'), lambda: self.copy_hist(True)).pack(side='left', padx=6)
        ui.Button(r, t('btn.save_as'), self.save_hist).pack(side='left')
        ui.Button(r, t('btn.clear_now'), self.clear_hist).pack(side='left', padx=6)
        self.hist_info = ui.label(r, '', 9, MUTED); self.hist_info.pack(side='right')
        self.update_keep_hint()

    def keep_label(self, v):
        return t('keep.off') if v == 0 else (t('keep.session') if v == SESSION else f'{v} min')

    # --- tabblad: samenvatting
    def _p_summary(self, p):
        tk, ttk = self.tk, self.ttk
        self.label(p, t('sum.how'), 9, MUTED, wraplength=760, justify='left').pack(anchor='w')
        self.sum_note = self.hint(p, '', pady=(6, 0))
        self.sum_fix = ui.Button(p, t('btn.keep_session'), lambda: (self.set_keep(SESSION), self.keep_seg.set(SESSION)))
        box = ttk.Frame(p); box.pack(fill='both', expand=True, pady=(8, 0))
        self.sum_txt = tk.Text(box, height=14, width=52, bg='#ffffff', fg=FG, relief='solid', bd=1, highlightthickness=0, wrap='word', padx=12, pady=10, font=ui.font(10), state='disabled', spacing3=3)
        self.sum_txt.tag_configure('head', foreground=ACC, font=ui.font(10, True)); self.sum_txt.tag_configure('muted', foreground=MUTED)
        sb = ttk.Scrollbar(box, command=self.sum_txt.yview); self.sum_txt.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y'); self.sum_txt.pack(side='left', fill='both', expand=True)
        r = ttk.Frame(p); r.pack(fill='x', pady=(8, 0))
        ui.Button(r, t('btn.make_summary'), lambda: self.make_summary()).pack(side='left')
        ui.Button(r, t('btn.copy'), self.copy_summary).pack(side='left', padx=6)
        ui.Button(r, t('btn.save_as'), self.save_summary).pack(side='left')
        self.sum_info = ui.label(r, '', 9, MUTED); self.sum_info.pack(side='right')
        self.render_summary()

    # --- tabblad: instellingen (taal, sneltoetsen, RAM, sprekers, algemeen, modellen en opslag)
    def _p_settings(self, p):
        tk, ttk = self.tk, self.ttk
        c = self.card(p, t('card.uilang'))
        self.ui_seg = ui.Choice(c, [('nl', 'Nederlands'), ('en', 'English')], self.set_ui_lang); self.ui_seg.frame.pack(anchor='w'); self.ui_seg.set(self.cfg['ui_lang'])
        c = self.card(p, t('card.hotkeys'), t('hk.desc'))
        self.sw_hk = self.toggle_row(c, t('hk.enable'), '', 'hotkeys_on', lambda v: self.apply_hotkeys())
        self.hk_vars, self.hk_status = {}, {}
        for act in hotkeys.DEFAULTS:
            r = ttk.Frame(c); r.pack(fill='x', pady=3)
            self.label(r, t('hk.' + act), 10, FG, width=26, anchor='w').pack(side='left')
            v = tk.StringVar(value=self.cfg['hotkeys'][act]); self.hk_vars[act] = v
            en = ttk.Entry(r, textvariable=v, width=18, justify='center'); en.pack(side='left'); en.bind('<KeyPress>', lambda e, a=act: self.capture_hotkey(e, a))
            st = ui.label(r, '', 9, MUTED); st.pack(side='left', padx=10); self.hk_status[act] = st
        ui.Button(c, t('hk.reset'), self.reset_hotkeys).pack(anchor='w', pady=(8, 0))
        self.hint(c, t('hk.capture')); self.refresh_hotkey_status()
        c = self.card(p, t('card.ram'), t('ram.desc'))
        self.ram_seg = ui.Choice(c, [(k, t('ram.' + k)) for k in RAM_MODES], lambda v: (self.changed('ram_mode', v), self.update_ram_hint()))
        self.ram_seg.frame.pack(anchor='w'); self.ram_seg.set(self.cfg['ram_mode']); self.ram_hint = self.hint(c); self.update_ram_hint()
        c = self.card(p, t('card.speakers'), t('spk.desc'))
        self.form_row(c, t('spk.max'), lambda r: self._seg_in(r, [(n, str(n)) for n in (2, 3, 4, 5, 6)], self.cfg['max_speakers'], lambda v: self.changed('max_speakers', v)))
        self.form_row(c, t('spk.sens'), lambda r: ui.Slider(r, 0.5, 2.0, self.cfg['spk_sens'], lambda x: self.changed('spk_sens', round(x, 2)), '{:.1f}×', res=0.1), True)
        self.hint(c, t('spk.note'))
        c = self.card(p, t('card.general'))
        self.toggle_row(c, t('opt.tidy'), t('opt.tidy_desc'), 'tidy_text')
        self.toggle_row(c, t('opt.auto_summary'), t('opt.auto_summary_desc'), 'auto_summary')
        self.toggle_row(c, t('opt.win_topmost'), t('opt.win_topmost_desc'), 'win_topmost', lambda v: self.root.attributes('-topmost', bool(v)))
        c = self.card(p, t('card.about'))
        self.label(c, t('about.by'), 10, FG, True).pack(anchor='w')
        r = self.ttk.Frame(c); r.pack(fill='x', pady=(8, 0))
        ui.Button(r, t('about.store'), lambda: self.open_url(STORE_URL)).pack(side='left')
        ui.Button(r, t('about.source'), lambda: self.open_url(GITHUB_URL)).pack(side='left', padx=8)
        self._p_storage(p)

    def open_url(self, url):
        try:
            import webbrowser; webbrowser.open(url)
        except Exception: pass

    def set_ui_lang(self, v):
        if self.running or v == self.cfg['ui_lang']: self.ui_seg.set(self.cfg['ui_lang']); return
        self.cfg['ui_lang'] = v; self.save(); set_lang(v); self.rebuild_ui()

    def rebuild_ui(self):
        self._hist_sig = None; self._build(); self.show_tab('settings'); self.apply_hotkeys()

    def update_ram_hint(self): self.ram_hint.configure(text=t('ram.hint_' + self.cfg['ram_mode']))

    def _p_storage(self, p):
        tk, ttk = self.tk, self.ttk
        c = self.card(p, t('card.space'))
        self.sum_models = self.label(c, t('store.models', n='…'), 10, FG); self.sum_models.pack(anchor='w')
        self.sum_prog = self.label(c, t('store.prog', n='…'), 10, FG); self.sum_prog.pack(anchor='w', pady=(2, 0))
        self.sum_ram = self.label(c, t('store.ram', n='…'), 10, FG); self.sum_ram.pack(anchor='w', pady=(2, 0))
        self.hint(c, t('store.note'))
        c = self.card(p, t('card.models'))
        self.rows = {}
        for k, title, short, mb, desc in MODEL_INFO:
            r = ttk.Frame(c); r.pack(fill='x', pady=4)
            txt = ttk.Frame(r); txt.pack(side='left', fill='x', expand=True)
            self.label(txt, self.model_title(k), 10, FG, True).pack(anchor='w')
            st = self.label(txt, '', 9, MUTED, wraplength=470, justify='left'); st.pack(anchor='w')
            pb = ttk.Progressbar(r, length=90, mode='determinate', maximum=100)
            b = ui.Button(r, t('btn.download'), lambda k=k: self.model_action(k)); b.pack(side='right')
            self.rows[k] = dict(status=st, btn=b, pb=pb, frame=r)
        self.extra_card = self.card(p, t('card.cleanup')); self.extra_card.pack_forget()
        self.extra_rows = {}
        for key, title in (('old', t('clean.old')), ('pip', t('clean.pip'))):
            r = ttk.Frame(self.extra_card); self.extra_rows[key] = r
            txt = ttk.Frame(r); txt.pack(side='left', fill='x', expand=True)
            self.label(txt, title, 10, FG, True).pack(anchor='w')
            lab = self.label(txt, '', 9, MUTED, wraplength=470, justify='left'); lab.pack(anchor='w')
            ui.Button(r, t('btn.cleanup'), lambda k=key: self.cleanup(k)).pack(side='right')
            self.extra_rows[key + '_label'] = lab
        r = ttk.Frame(p); r.pack(fill='x'); self.store_btns = r
        ui.Button(r, t('btn.open_models'), lambda: (MODELS_DIR.mkdir(parents=True, exist_ok=True), self.open_dir(MODELS_DIR))).pack(side='left')
        ui.Button(r, t('btn.open_prog'), lambda: self.open_dir(INSTALL_DIR)).pack(side='left', padx=8)
        foot = ttk.Frame(p); foot.pack(fill='x', pady=(10, 4))
        self.label(foot, t('ver_oss', v=VERSION), 9, MUTED).pack(side='left')
        lk = self.label(foot, t('licenses'), 9, ACC, True); lk.pack(side='right'); lk.configure(cursor='hand2')
        lk.bind('<Button-1>', lambda e: self.open_dir(BASE / 'THIRD_PARTY_NOTICES.txt'))

    def open_dir(self, p):
        try: os.startfile(str(p))
        except Exception: pass

    # ---------- opslag
    def startup(self):
        if (BASE / 'runtime' / 'venv').exists() and not (BASE / 'runtime' / 'slim.ok').exists():
            self.q.put(('status', t('status.slim_start'), 'info'))
            if slim_upgrade(): self.q.put(('status', t('status.slim_done'), 'ok'))
        for n in INFO:                                   # modellen uit een vorige versie overnemen: nooit opnieuw downloaden
            try:
                if migrate_old(n): log('model overgenomen uit oude cache:', n)
            except Exception: log(traceback.format_exc())
        self.refresh_storage()

    def refresh_storage(self):
        info = {}
        for k in INFO:
            d = model_dir(k)
            info[k] = (is_downloaded(k), dir_size(d) if d.exists() else 0)
        prog = dir_size(INSTALL_DIR) if FROZEN else (dir_size(BASE / 'runtime') if (BASE / 'runtime').exists() else dir_size(BASE))
        self.q.put(('storage', info, prog, old_total(), pip_cache_size()))

    def apply_storage(self, info, prog, old, pipc):
        self.downloaded = {k: v[0] for k, v in info.items()}
        total = sum(v[1] for v in info.values())
        self.sum_models.configure(text=t('store.models', n=fmt_mb(total)))
        self.sum_prog.configure(text=t('store.prog', n=fmt_mb(prog)))
        self.sum_ram.configure(text=t('store.ram', n=f'{ram_mb():.0f} MB'))
        for key, size, txt in (('old', old, t('clean.old_desc')), ('pip', pipc if pipc > 5e6 else 0, t('clean.pip_desc'))):
            self.extra_rows[key].pack_forget()
            if size > 0:
                self.extra_rows[key + '_label'].configure(text=f'{fmt_mb(size)} · {txt}'); self.extra_rows[key].pack(fill='x', pady=3)
        self.extra_card.pack_forget()
        if old > 0 or pipc > 5e6: self.extra_card.pack(fill='x', pady=(0, 12), before=self.store_btns)
        for k, (ok, size) in info.items():
            row = self.rows[k]
            if k in self.dl_threads: continue
            row['pb'].pack_forget()
            if ok:
                row['status'].configure(text=t('store.on_pc', size=fmt_mb(size)), fg=GOOD); row['btn'].style('ghost', t('btn.delete'), True)
            else:
                row['status'].configure(text=t('store.not_dl', mb=INFO[k]['mb'], desc=t('modeld.' + k)), fg=MUTED); row['btn'].style('primary', t('btn.download'), True)
            row['btn'].pack(side='right')
        for k in MAIN_MODELS:
            ok = self.downloaded.get(k)
            self.model_seg.sub(k, t('model.on_pc') if ok else f'± {INFO[k]["mb"]} MB', GOOD if ok else MUTED)
        self.update_hint()
        extra = (old if old > 0 else 0) + (pipc if pipc > 5e6 else 0)
        if extra > 0 and not self.running and not self.busy:
            self.set_status(t('status.cleanup_tip', n=fmt_mb(extra)))

    def cleanup(self, key):
        from tkinter import messagebox
        what = t('clean.old_what') if key == 'old' else t('clean.pip_what')
        if not messagebox.askyesno(t('btn.cleanup'), t('clean.ask', what=what)): return
        def work():
            (purge_old if key == 'old' else purge_pip_cache)(); self.refresh_storage()
        threading.Thread(target=work, daemon=True).start()

    def update_hint(self):
        k = self.cfg['model']; ok = self.downloaded.get(k)
        txt = t('modeld.' + k) + '. ' + (t('model.hint_have') if ok else t('model.hint_dl', mb=INFO[k]['mb']))
        if k in ('tiny', 'base') and self.cfg['src_lang'] != 'en': txt += '\n' + t('model.rec')
        self.model_hint.configure(text=txt)

    def model_title(self, k): return t('model.' + k) if k in MAIN_MODELS else t('modelx.' + k)

    def model_action(self, k):
        from tkinter import messagebox
        if self.running and k == self.cfg['model'] and self.downloaded.get(k):
            messagebox.showinfo(t('model.in_use'), t('model.in_use_desc')); return
        if self.downloaded.get(k):
            if messagebox.askyesno(t('model.delete_title'), t('model.delete_ask', name=self.model_title(k))):
                delete_model(k); threading.Thread(target=self.refresh_storage, daemon=True).start()
            return
        self.start_download(k)

    def start_download(self, k, then=None):
        row = self.rows[k]; self.dl_threads.add(k)
        row['btn'].style(text=t('btn.busy'), enabled=False); row['pb'].pack(side='right', padx=8); row['status'].configure(text=t('store.downloading'), fg=MUTED)
        def work():
            try:
                ensure_model(k, lambda f: self.q.put(('dlprogress', k, f)))
                self.q.put(('dldone', k, None, then))
            except Exception as e:
                log(traceback.format_exc()); self.q.put(('dldone', k, str(e), then))
        threading.Thread(target=work, daemon=True).start()

    # ---------- zwevende ondertitelbalk
    def _overlay(self):
        import tkinter.font as tkfont
        tk = self.tk
        self.ov = tk.Toplevel(self.root); self.ov.withdraw(); self.ov.overrideredirect(True)
        self.ov.attributes('-topmost', True)
        self.font = tkfont.Font(family=self.cfg['font_family'], size=self.cfg['font_size'])
        self.txt = tk.Text(self.ov, bd=0, highlightthickness=0, wrap='word', height=1, width=20, padx=18, pady=8, cursor='arrow', takefocus=0,
                           font=self.font, state='disabled', spacing1=2, spacing3=2)
        self.txt.tag_configure('c'); self.txt.tag_configure('t')
        for i, col in enumerate(SPK_COLORS): self.txt.tag_configure(f'spk{i}', foreground=col)
        self.txt.pack(); self._ov_styled = False
        for w in (self.ov, self.txt):
            w.bind('<ButtonPress-1>', lambda e: setattr(self, '_d', (e.x_root - self.ov.winfo_x(), e.y_root - self.ov.winfo_y())))
            w.bind('<B1-Motion>', lambda e: self.ov.geometry(f'+{e.x_root - self._d[0]}+{e.y_root - self._d[1]}'))
            w.bind('<ButtonRelease-1>', lambda e: self.save_pos())

    def apply_style(self):
        """Past de ondertitelbalk (en het voorbeeld) aan op de instellingen."""
        c = self.cfg
        self.font.configure(family=c['font_family'], size=c['font_size'], weight='bold' if c['bold'] else 'normal')
        bg = KEY if c['no_bg'] else c['bg']
        self.ov.configure(bg=bg); self.txt.configure(bg=bg, fg=c['fg'])
        self.txt.tag_configure('c', foreground=c['fg'], justify=c['align']); self.txt.tag_configure('t', foreground=c['fg_tent'], justify=c['align'])
        for i in range(len(SPK_COLORS)): self.txt.tag_configure(f'spk{i}', justify=c['align'])      # de uitlijning van een regel komt van het eerste stuk: ook bij de sprekernaam
        try: self.ov.attributes('-alpha', c['opacity'])
        except Exception: pass
        try: self.ov.attributes('-transparentcolor', KEY if c['no_bg'] else '')
        except Exception: pass
        self.maxchars = max(24, int(self.root.winfo_screenwidth() * c['width_pct'] / 100 / max(1, self.font.measure('0'))))
        if getattr(self, 'prev', None):
            try:
                self.prev.configure(font=(c['font_family'], max(10, min(40, c['font_size'])), 'bold' if c['bold'] else 'normal'), fg=c['fg'],
                                    bg=c['bg'] if not c['no_bg'] else '#2a2a3a')
            except Exception: pass
        if getattr(self, '_test_until', 0) > time.time(): self.show_test()           # voorbeeld op het scherm meebewegen met je keuzes

    def apply_topmost(self):
        self.ov.attributes('-topmost', bool(self.cfg['ov_topmost']))
        if self.cfg['ov_topmost'] and self.ov.winfo_viewable(): win_topmost(self.ov)

    def apply_clickthrough(self):
        on = bool(self.cfg['click_through'])
        win_exstyle(self.ov, add=WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | (WS_EX_TRANSPARENT if on else 0), remove=0 if on else WS_EX_TRANSPARENT)

    def spk_label(self, spk):
        return '' if (spk is None or not self.cfg['speakers']) else t('spk.fmt', n=spk + 1) + ':'

    def render(self, committed, tentative, spk='cur'):
        if self.hidden or self.paused: return
        spk = self.cur_spk if spk == 'cur' else spk
        label = self.spk_label(spk)
        key = (label, committed, tentative, spk)
        shown = self.ov.winfo_viewable()
        if shown and key == getattr(self, '_last_render', None):         # niets veranderd: alleen de verberg-timer verlengen
            self._arm_hide(); return
        self._last_render = key
        total = len(label) + len(committed) + len(tentative) + 2
        width = min(self.maxchars, max(14, total + 2))
        if shown: width = max(width, int(self.txt.cget('width')))          # alleen breder worden tijdens een zin: de balk springt niet heen en weer
        self.txt.configure(state='normal'); self.txt.delete('1.0', 'end')
        self.txt.configure(width=width)
        if label: self.txt.insert('end', label + ' ', f'spk{spk % len(SPK_COLORS)}')
        if committed: self.txt.insert('end', committed, 'c')
        if tentative: self.txt.insert('end', (' ' if committed else '') + tentative, 't')
        self.txt.update_idletasks()
        lines = self.txt.count('1.0', 'end-1c', 'displaylines')
        self.txt.configure(height=max(1, min(self.cfg['lines'], lines[0] if lines else 1)), state='disabled')
        if not shown:
            self.ov.deiconify(); self.ov.attributes('-topmost', bool(self.cfg['ov_topmost']))
        self.place_overlay()
        if not shown or not self._ov_styled: self._ov_styled = True; self.apply_clickthrough()
        self._arm_hide()

    def _arm_hide(self):
        if self.hide_job: self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(self._hold_ms, self.clear_caption)

    _hold_ms = 4500

    def show_test(self):
        """Toont een voorbeeldondertitel op het scherm, zodat je ziet hoe het eruit komt."""
        self.hidden = False; self._sync_buttons()
        self._hold_ms = 7000; self._test_until = time.time() + 7
        self.render(t('look.sample'), '', 0 if self.cfg['speakers'] else None)
        self._hold_ms = 4500

    def place_overlay(self):
        self.ov.update_idletasks()
        w, h = self.ov.winfo_reqwidth(), self.ov.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        cx = self.cfg.get('cx') if self.cfg.get('cx') is not None else sw // 2
        by = self.cfg.get('by') if self.cfg.get('by') is not None else int(sh * 0.9)
        self.ov.geometry(f'+{max(0, int(cx - w / 2))}+{max(0, int(by - h))}')

    def clear_caption(self):
        self.ov.withdraw(); self.done = []; self.cur = []; self.tent = ''; self._last_render = None

    def line_text(self):
        label = self.spk_label(self.cur_spk)
        limit = self.maxchars * 2 - 4 - len(label)
        cur = ' '.join(self.cur)
        prev = self.done[-1][1] if self.done and self.done[-1][0] == self.cur_spk else ''
        committed = (prev + ' ' + cur).strip() if len(prev) + len(cur) + len(self.tent) + 1 <= limit else cur
        words = committed.split(' ')
        while len(committed) + len(self.tent) + 1 > limit and len(words) > 1:
            words.pop(0); committed = ' '.join(words)
        if self.cfg['tidy_text']: committed = cleanup.tidy(committed)
        return committed, self.tent

    def _end_line(self, lang):
        """Rond de regel af (bijvoorbeeld bij een sprekerwissel) en sla de zin op."""
        if self.cur: self.done = [(self.cur_spk, ' '.join(self.cur))]; self.cur = []
        self.close_sentence(lang)

    def on_words(self, commit, tent, ms, secs, lang, final=False, spk=None):
        if not self.cfg['speakers']: spk = None
        if commit and spk is not None:
            if self.cur_spk is not None and spk != self.cur_spk and (self.cur or self.sent): self._end_line(lang)
            self.cur_spk = spk
        for a_, b_, w in commit:
            if not self.sent: self.sent_spk = self.cur_spk
            self.cur.append(w); self.sent.append((a_, b_, w))
            ends = bool(re.search(r'[.!?…]$', w))
            if ends and len(self.cur) >= 3: self.done = [(self.cur_spk, ' '.join(self.cur))]; self.cur = []
            if (ends and len(self.sent) >= 3) or len(self.sent) >= 30: self.close_sentence(lang)
        if final:                                        # pauze: wat nog openstond is nu een afgeronde zin
            self._end_line(lang)
        self.tent = tent
        committed, tentative = self.line_text()
        if ms and self.device != 'GPU' and self.cfg['model'] in ('tiny', 'base') and not self._advised:
            self._ms_hist.append(ms)
            if len(self._ms_hist) >= 12:
                self._advised = True
                if sorted(self._ms_hist)[len(self._ms_hist) // 2] < 350: self.set_status(t('advice.upgrade'), 'ok')
        if ms:
            who = f' · {t("stats.lang", name=lang_name(lang))}' if lang and (self.cfg['src_lang'] == 'auto' or self.two_way) else ''
            hint = '  ·  ' + t('stats.slow') if self.device == 'CPU' and ms > 1500 else ''
            self.stats.configure(text=f'{self.device}: {t("stats.recog")} {ms / 1000:.1f} s{who} · RAM {ram_mb():.0f} MB{hint}')
        if self.translating and self.tr:
            if committed or tentative: self.tr.ask((committed + ' ' + tentative).strip(), lang or 'auto')
        elif committed or tentative: self.render(committed, tentative)

    # ---------- transcript (alleen in het geheugen)
    def set_keep(self, v):
        self.cfg['keep'] = v; self.save(); self.prune_hist(); self.update_keep_hint(); self.render_hist(force=True); self.refresh_summary_note()

    def update_keep_hint(self):
        k = self.cfg['keep']
        self.keep_hint.configure(text=t('keep.hint_off') if k == 0 else (t('keep.hint_session') if k == SESSION else t('keep.hint', k=k)))

    def close_sentence(self, lang):
        words, self.sent = self.sent, []
        text = ' '.join(w[2] for w in words).strip()
        if self.cfg['tidy_text']: text = cleanup.tidy(text)
        if not text or self.cfg['keep'] <= 0: return
        self.eid += 1
        e = dict(id=self.eid, t0=words[0][0], t1=words[-1][1], wall=time.time(), text=text, tr=None, spk=self.sent_spk if self.cfg['speakers'] else None, mark=False, lang=lang)
        self.hist.append(e); self.prune_hist(); self.hist_ver += 1
        tgt = self.target_for(lang or 'auto')
        if tgt and tgt != lang:
            def work():
                e['tr'] = translate(text, lang or 'auto', tgt); self.hist_ver += 1
            threading.Thread(target=work, daemon=True).start()

    def prune_hist(self):
        keep = self.cfg['keep']
        if keep <= 0:
            if self.hist: self.hist = []; self.hist_ver += 1
            return
        cutoff = time.time() - keep * 60; n = len(self.hist)
        self.hist = [e for e in self.hist if e['mark'] or e['wall'] >= cutoff]          # gemarkeerde zinnen blijven staan
        if len(self.hist) > MAX_ENTRIES:
            drop, kept = len(self.hist) - MAX_ENTRIES, []
            for e in self.hist:
                if drop > 0 and not e['mark']: drop -= 1; continue                    # oudste niet-gemarkeerde zinnen vallen als eerste af
                kept.append(e)
            self.hist = kept
        if len(self.hist) != n: self.hist_ver += 1

    def toggle_mark(self, eid):
        for e in self.hist:
            if e['id'] == eid: e['mark'] = not e['mark']; break
        self.hist_ver += 1; self.render_hist(force=True)

    def render_hist(self, force=False):
        if self.tab != 'transcript': return
        self.prune_hist(); q = self.search_var.get()
        entries = insights.search(self.hist, q)
        sig = (len(self.hist), self.hist_ver, q)
        if sig == self._hist_sig and not force: return
        self._hist_sig = sig
        tx = self.hist_txt; at_end = tx.yview()[1] >= 0.98; top = tx.yview()[0]
        tx.configure(state='normal'); tx.delete('1.0', 'end')
        if not self.hist: tx.insert('end', t('hist.empty'), 'time')
        elif not entries: tx.insert('end', t('search.none'), 'time')
        terms = [x for x in q.lower().split() if x]
        for e in entries:
            start = tx.index('end-1c')
            st = f'star{e["id"]}'
            tx.insert('end', '★ ' if e['mark'] else '☆ ', ('star_on' if e['mark'] else 'star_off', st))
            tx.tag_bind(st, '<Button-1>', lambda ev, i=e['id']: self.toggle_mark(i))
            tx.tag_bind(st, '<Enter>', lambda ev: tx.configure(cursor='hand2')); tx.tag_bind(st, '<Leave>', lambda ev: tx.configure(cursor='arrow'))
            tx.insert('end', time.strftime('%H:%M:%S  ', time.localtime(e['wall'])), 'time')
            if e.get('spk') is not None: tx.insert('end', t('spk.fmt', n=e['spk'] + 1) + '  ', f'spk{e["spk"] % len(SPK_COLORS)}')
            self._insert_hl(tx, e['text'], terms)
            if e['mark']: tx.tag_add('marked', start, 'end-1c')
            tx.insert('end', '\n')
            if e.get('tr'):
                a = tx.index('end-1c'); tx.insert('end', '            ↳ ', 'tr'); self._insert_hl(tx, e['tr'], terms, 'tr'); tx.insert('end', '\n')
        tx.configure(state='disabled')
        if q: tx.yview_moveto(0)
        elif at_end: tx.yview_moveto(1.0)
        else: tx.yview_moveto(top)
        if self.hist:
            mins = (time.time() - self.hist[0]['wall']) / 60; marks = sum(1 for e in self.hist if e['mark'])
            info = t('hist.info', n=len(self.hist), m=f'{mins:.1f}')
            if marks: info += ' · ' + t('hist.marked', n=marks)
            if q: info = t('search.count', n=len(entries)) + ' · ' + info
            self.hist_info.configure(text=info)
        else: self.hist_info.configure(text='')

    def _insert_hl(self, tx, text, terms, base=None):
        """Voegt tekst in en kleurt de gevonden zoektermen."""
        def ins(chunk, extra=()):
            tags = tuple(extra) + ((base,) if base else ())
            tx.insert('end', chunk, tags) if tags else tx.insert('end', chunk)
        pos, low = 0, text.lower()
        for a, b in sorted((m.start(), m.end()) for term in terms for m in re.finditer(re.escape(term), low)):
            if a < pos: continue
            ins(text[pos:a]); ins(text[a:b], ('hit',)); pos = b
        ins(text[pos:])

    def copy_hist(self, only_marked=False):
        self.prune_hist(); src = [e for e in self.hist if e['mark']] if only_marked else self.hist
        src = insights.search(src, self.search_var.get())
        if not src: self.hist_info.configure(text=t('hist.nothing_copy')); return
        self.root.clipboard_clear(); self.root.clipboard_append(build_txt(src, t('spk.fmt'))); self.root.update()
        self.hist_info.configure(text=t('hist.copied'))

    def save_hist(self):
        from tkinter import filedialog
        self.prune_hist()
        if not self.hist: self.hist_info.configure(text=t('hist.nothing_save')); return
        path = filedialog.asksaveasfilename(title=t('hist.save_title'), defaultextension='.txt', initialfile='transcript ' + time.strftime('%Y-%m-%d %H-%M'),
                                            filetypes=[(t('ft.txt'), '*.txt'), (t('ft.srt'), '*.srt')])
        if not path: return
        try:
            data = build_srt(self.hist, t('spk.fmt')) if path.lower().endswith('.srt') else build_txt(self.hist, t('spk.fmt'))
            Path(path).write_text(data, 'utf-8'); self.hist_info.configure(text=t('hist.saved'))
        except Exception as e: self.hist_info.configure(text=t('hist.failed', e=str(e))[:50])

    def clear_hist(self):
        self.hist = []; self.sent = []; self.summary_text = ''; self.hist_ver += 1; self.render_hist(force=True); self.render_summary()

    # ---------- samenvatting en actiepunten (lokaal, zonder AI-model)
    def make_summary(self, auto=False):
        self.prune_hist(); ents = list(self.hist)
        labels = {k: t('sum.' + k) for k in ('title', 'summary', 'actions', 'marked', 'none', 'topics', 'duration')}
        self.summary_text = insights.build_summary_text(ents, labels, t('spk.fmt'))
        self.render_summary()
        self.sum_info.configure(text=t('sum.auto_done') if auto else t('sum.done'))

    def render_summary(self):
        if not getattr(self, 'sum_txt', None): return
        tx = self.sum_txt; tx.configure(state='normal'); tx.delete('1.0', 'end')
        if not self.summary_text: tx.insert('end', t('sum.empty'), 'muted')
        else:
            heads = {t('sum.summary').upper(), t('sum.actions').upper(), t('sum.marked').upper()}
            for line in self.summary_text.splitlines():
                tx.insert('end', line + '\n', 'head' if line.strip() in heads else None)
        tx.configure(state='disabled'); self.refresh_summary_note()

    def refresh_summary_note(self):
        if not getattr(self, 'sum_note', None): return
        k = self.cfg['keep']
        limited = 0 < k < SESSION
        self.sum_note.configure(text=t('sum.note_off') if k == 0 else (t('sum.note_limited', k=k) if limited else t('sum.note_ok')))
        if limited: self.sum_fix.pack(anchor='w', pady=(8, 0))
        else: self.sum_fix.pack_forget()

    def copy_summary(self):
        if not self.summary_text: self.sum_info.configure(text=t('hist.nothing_copy')); return
        self.root.clipboard_clear(); self.root.clipboard_append(self.summary_text); self.root.update(); self.sum_info.configure(text=t('hist.copied'))

    def save_summary(self):
        from tkinter import filedialog
        if not self.summary_text: self.sum_info.configure(text=t('hist.nothing_save')); return
        path = filedialog.asksaveasfilename(title=t('sum.save_title'), defaultextension='.txt', initialfile='samenvatting ' + time.strftime('%Y-%m-%d %H-%M'), filetypes=[(t('ft.txt'), '*.txt')])
        if not path: return
        try: Path(path).write_text(self.summary_text, 'utf-8'); self.sum_info.configure(text=t('hist.saved'))
        except Exception as e: self.sum_info.configure(text=t('hist.failed', e=str(e))[:50])

    # ---------- sneltoetsen
    def apply_hotkeys(self):
        if not self.cfg['hotkeys_on']: self.hk.stop(); self.hk_state = {}
        else: self.hk_state = self.hk.start(self.cfg['hotkeys'])
        self.refresh_hotkey_status()

    def refresh_hotkey_status(self):
        if not getattr(self, 'hk_status', None): return
        for act, lab in self.hk_status.items():
            try:
                if not self.cfg['hotkeys_on']: lab.configure(text=t('hk.off'), fg=MUTED); continue
                st = self.hk_state.get(act, 'ok' if hotkeys.HotkeyManager.supported() else 'unsupported')
                lab.configure(text={None: t('hk.active'), 'ok': t('hk.active'), 'taken': t('hk.taken'), 'invalid': t('hk.invalid'), 'unsupported': t('hk.unsupported')}.get(st, ''),
                              fg=GOOD if st in (None, 'ok') else WARN)
            except Exception: pass

    def capture_hotkey(self, e, act):
        """Klik in het vak en druk de gewenste combinatie in."""
        ks = e.keysym
        if ks in ('Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Shift_L', 'Shift_R', 'Super_L', 'Super_R', 'Win_L', 'Win_R'): return 'break'
        if ks in ('BackSpace', 'Delete'): return 'break'
        mods = []
        if e.state & 0x4: mods.append('Ctrl')
        if e.state & (0x20000 if os.name == 'nt' else 0x8): mods.append('Alt')
        if e.state & 0x1: mods.append('Shift')
        key = {'Return': 'Enter', 'Prior': 'PageUp', 'Next': 'PageDown', 'Escape': 'Esc'}.get(ks, ks.upper() if len(ks) == 1 else ks)
        if re.fullmatch(r'F\d+', key, re.I): key = key.upper()
        combo = '+'.join(mods + [key])
        try: combo = hotkeys.normalize(combo)
        except ValueError:
            self.hk_status[act].configure(text=t('hk.invalid'), fg=WARN); return 'break'
        self.hk_vars[act].set(combo); self.cfg['hotkeys'][act] = combo; self.save(); self.apply_hotkeys(); self.refresh_hints(); return 'break'

    def reset_hotkeys(self):
        self.cfg['hotkeys'] = dict(hotkeys.DEFAULTS); self.save()
        for a, v in self.hk_vars.items(): v.set(hotkeys.DEFAULTS[a])
        self.apply_hotkeys(); self.refresh_hints()

    def refresh_hints(self): self.hk_hint.configure(text=t('hint.hotkeys', **self.hk_names()))

    def hotkey_action(self, a):
        {'toggle': self.toggle, 'pause': self.toggle_pause, 'hide': self.toggle_hide, 'lock': self.toggle_lock}.get(a, lambda: None)()

    def toggle_pause(self):
        if not self.running or self.busy: return
        self.paused = not self.paused
        if self.rec: self.rec.paused = self.paused
        if self.paused: self.clear_caption(); self.set_chip(t('chip.paused'), WARN)
        else: self.set_chip(t('chip.live'), GOOD)
        self._sync_buttons()

    def toggle_hide(self):
        self.hidden = not self.hidden
        if self.hidden: self.ov.withdraw()
        self._sync_buttons()

    def toggle_lock(self):
        self.cfg['click_through'] = not self.cfg['click_through']; self.save(); self.apply_clickthrough()
        self.set_status(t('status.locked') if self.cfg['click_through'] else t('status.unlocked'), 'ok')

    def _sync_buttons(self):
        on = self.running and not self.busy
        self.btn_pause.style(text=t('btn.resume') if self.paused else t('btn.pause'), enabled=on)
        self.btn_hide.style(text=t('btn.show') if self.hidden else t('btn.hide'), enabled=True)

    # ---------- instellingen
    def save_pos(self):
        self.cfg['cx'] = self.ov.winfo_x() + self.ov.winfo_width() // 2; self.cfg['by'] = self.ov.winfo_y() + self.ov.winfo_height(); self.save()
    def save(self):
        try: CONFIG.write_text(json.dumps(self.cfg), 'utf-8')
        except Exception: pass
    def changed(self, k, v):
        self.cfg[k] = v; self.save()
        if k == 'model': self.update_hint()

    def set_speakers(self, on):
        if self.rec: self.rec.diar = speakers.Diarizer(self.cfg['max_speakers'], self.cfg['spk_sens']) if on else None
        if not on: self.cur_spk = None

    def set_status(self, text, kind='info'):
        self.status.configure(text=text, fg={'err': ERR, 'ok': GOOD}.get(kind, MUTED))
    def set_chip(self, text, color): self.chip.configure(text='●  ' + text, fg=color)

    def target_for(self, src):
        """In welke taal vertalen we tekst die in 'src' is gesproken? None = niet vertalen."""
        if self.two_way:
            a, b = self.pair
            return b if src == a else (a if src == b else (a if src not in (None, 'auto') else None))
        return None if self.target == 'none' else self.target

    @property
    def translating(self): return self.two_way or self.target != 'none'

    # ---------- start / stop
    def toggle(self):
        if self.busy: return
        if self.running: self.stop()
        else: self.start()

    def lock_controls(self, on):
        self._lock_combos(on); self.model_seg.lock(on); self.audio_seg.lock(on); self.acc_seg.lock(on)

    def _sync_running_ui(self):
        self.btn.style('danger' if self.running else 'primary', t('btn.stop') if self.running else t('btn.start'))
        self.lock_controls(self.running); self._sync_buttons()

    def start(self):
        two = self.cfg['two_way']
        source = 'auto' if two else self.cfg['src_lang']; key = self.cfg['model']
        if two and self.cfg['pair_a'] == self.cfg['tgt_lang']:
            from tkinter import messagebox
            messagebox.showinfo(t('lang.same_title'), t('lang.same_desc')); return
        repo = resolve_model(key, source == 'en')
        if not is_downloaded(repo):
            from tkinter import messagebox
            mb = INFO.get(repo, {}).get('mb', 150)
            if not messagebox.askyesno(t('dl.title'), t('dl.ask', name=self.model_title(repo), mb=mb)): return
        self.running = True; self.busy = True; self.paused = False; self._ms_hist = []; self._advised = False
        self.two_way = two; self.target = 'none' if two else self.cfg['tgt_lang']; self.pair = (self.cfg['pair_a'], self.cfg['tgt_lang'])
        self.hero.configure(text=t('hero.loading')); self._sync_running_ui()
        self.set_chip(t('chip.loading'), WARN); self.set_status(t('status.preparing'))
        threading.Thread(target=self._boot, args=(source, repo, dict(self.cfg)), daemon=True).start()

    def _boot(self, source, repo, cfg):
        try:
            t0 = time.time(); prof = RAM_MODES[cfg['ram_mode']]
            if not is_downloaded(repo):
                self.q.put(('status', t('status.downloading', p=0), 'info'))
                ensure_model(repo, lambda f: self.q.put(('status', t('status.downloading', p=int(f * 100)), 'info')))
            if not self.running: return
            self.q.put(('status', t('status.loading'), 'info'))
            model, device = load_model(repo, prof['threads'])
            if not self.running: return
            self.device = device
            self.q.put(('status', t('status.warming'), 'info'))
            list(model.transcribe(np.zeros(SR, np.float32), beam_size=1, word_timestamps=True)[0])
            trim_memory()                      # laadpiek teruggeven aan Windows
            diar = speakers.Diarizer(cfg['max_speakers'], cfg['spk_sens']) if cfg['speakers'] else None
            allowed = {cfg['pair_a'], cfg['tgt_lang']} if cfg['two_way'] else None
            loader = (lambda: load_model(repo, prof['threads'])) if prof['idle'] else None
            self.rec = Recognizer(model, device, source, self.q.put, profile=prof, loader=loader, diar=diar, allowed=allowed, beam=BEAMS[cfg['accuracy']], vocab=cfg['vocab'], recheck=cfg['recheck'], stable=cfg['stable_view']); self.rec.start()
            if self.translating: self.tr = Translator(self.target_for, self.q.put); self.tr.start()
            self.audio_in = AudioInput(self.rec.feed, cfg['audio_mode'], cfg['audio_last'], on_switch=lambda k: self.q.put(('audio', k)))
            kind = self.audio_in.start()
            self.q.put(('audio', kind))
            self.q.put(('live', t('status.live', device=device) + f' · {t("audio.k_" + kind)} · ' + t('status.ready_in', s=int(time.time() - t0))))
        except Exception as e:
            log(traceback.format_exc()); self.q.put(('status', t('status.error', e=e), 'err')); self.q.put(('stopped',))

    def stop(self, summarize=True):
        was_running = self.running
        self.running = False; self.busy = False; self.paused = False
        if self.audio_in: self.audio_in.stop(); self.audio_in = None
        rec, self.rec = self.rec, None
        if rec: rec.running = False; threading.Thread(target=self._release, args=(rec,), daemon=True).start()
        if self.tr: self.tr.running = False; self.tr.ev.set(); self.tr = None
        self.hero.configure(text=t('hero.ready')); self._sync_running_ui()
        self.clear_caption(); self.cur_spk = None; self.meter['value'] = 0
        if self.sent: self.close_sentence(None)
        if summarize and self.cfg['auto_summary'] and was_running and not self.cfg['wipe_on_stop'] and len(self.hist) >= 6 and self.cfg['keep'] > 0:
            self.make_summary(auto=True); self.set_status(t('status.summary_ready'), 'ok'); self.show_tab('summary')
        else: self.set_status(t('status.stopped'))
        if self.cfg['wipe_on_stop']: self.clear_hist()
        self.set_chip(t('chip.stopped'), MUTED); self.stats.configure(text='')

    def _release(self, rec):
        """Model uit het geheugen halen zodra het stoppen klaar is."""
        rec.join(timeout=8); rec.model = None
        del rec; trim_memory()

    # ---------- UI-wachtrij
    def poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                kind = m[0]
                if kind == 'status':
                    self.set_status(m[1], m[2])
                    if m[2] == 'err': self.set_chip(t('chip.error'), ERR)
                elif kind == 'live':
                    self.busy = False; self.set_chip(t('chip.live'), GOOD); self.set_status(m[1], 'ok'); self.hero.configure(text=t('hero.live')); self._sync_buttons()
                elif kind == 'stopped': self.stop()
                elif kind == 'audio':
                    self.audio_kind = m[1]; self.cfg['audio_last'] = m[1]; self.save()
                    self.audio_lbl.configure(text=t('audio.active', src=t('audio.k_' + m[1])))
                elif kind == 'hotkey': self.hotkey_action(m[1])
                elif kind == 'words' and self.running: self.on_words(*m[1:])
                elif kind == 'translated' and self.running and self.translating: self.render(m[1], '')
                elif kind == 'storage': self.apply_storage(*m[1:])
                elif kind == 'dlprogress': self.rows[m[1]]['pb']['value'] = m[2] * 100; self.rows[m[1]]['status'].configure(text=t('store.downloading_p', p=int(m[2] * 100)))
                elif kind == 'dldone':
                    self.dl_threads.discard(m[1])
                    if m[2]: self.rows[m[1]]['status'].configure(text=t('store.dl_failed', e=m[2][:60]), fg=ERR)
                    threading.Thread(target=self.refresh_storage, daemon=True).start()
        except queue.Empty: pass
        self.tick += 1
        if self.tick % 16 == 0:                          # ongeveer elke seconde
            self.prune_hist()
            if self.tab == 'transcript': self.render_hist()
            r = f'RAM {ram_mb():.0f} MB'; self.side_ram.configure(text=r)
            if self.tab == 'storage': self.sum_ram.configure(text=t('store.ram', n=f'{ram_mb():.0f} MB'))
        if self.tick % 32 == 0 and self.cfg['ov_topmost'] and self.ov.winfo_viewable(): win_topmost(self.ov)   # blijft boven games en vensters
        if self.rec:
            self.meter['value'] = min(1.0, (self.rec.level ** 0.5) * 1.6) * 100
        self.root.after(60, self.poll)

    def close(self):
        self.hk.stop(); self.stop(False); self.hist = []; self.sent = []; self.summary_text = ''; self.save(); self.root.destroy()


def boost_priority():
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x8000)   # ABOVE_NORMAL
    except Exception: pass

def selftest():
    """Controleert dat alle onderdelen in de (geinstalleerde) versie werken. Gebruikt door de automatische bouw."""
    out, ok = [], [True]
    def check(name, fn):
        try: out.append(f'OK    {name}: {fn()}')
        except Exception as e: ok[0] = False; out.append(f'FOUT  {name}: {type(e).__name__}: {e}')
    install_stubs()
    check('numpy', lambda: __import__('numpy').__version__)
    check('ctranslate2 + int8', lambda: (lambda c: f"{c.__version__}, int8 ondersteund: {'int8' in c.get_supported_compute_types('cpu')}")(__import__('ctranslate2')))
    check('tokenizers', lambda: __import__('tokenizers').__version__)
    def fw():
        import faster_whisper
        from faster_whisper.feature_extractor import FeatureExtractor
        return f"{faster_whisper.__version__}, mel {FeatureExtractor()(np.zeros(SR * 2, np.float32)).shape}"
    check('faster-whisper', fw)
    check('tkinter', lambda: __import__('tkinter').TkVersion)
    def files():
        missing = [f for f in ('icon.ico', 'icon.png', 'THIRD_PARTY_NOTICES.txt', 'LICENSE') if not (BASE / f).exists()]
        if missing: raise FileNotFoundError('ontbreekt: ' + ', '.join(missing))
        return 'aanwezig'
    check('icoon en licenties', files)
    if os.name == 'nt': check('pyaudiowpatch', lambda: __import__('pyaudiowpatch').__version__)
    def modules():
        import i18n, uikit
        for lang in ('nl', 'en'):
            set_lang(lang)
            if t('btn.start') == 'btn.start': raise RuntimeError('vertalingen ontbreken: ' + lang)
        set_lang('nl')
        return 'i18n, uikit, speakers, insights, hotkeys, audio_select'
    check('eigen modules', modules)
    def diar():
        sr = SR; x = np.arange(sr * 2) / sr
        def voice(f0): return (sum(np.sin(2 * np.pi * f0 * k * x) / k for k in range(1, 12)) * 0.05).astype(np.float32)
        d = speakers.Diarizer(3); a = d.assign(voice(110)); b = d.assign(voice(230)); b = d.assign(voice(230))
        if a == b or d.count != 2: raise RuntimeError(f'twee stemmen niet gescheiden ({a}, {b}, {d.count})')
        return '2 stemmen gescheiden'
    check('sprekerherkenning', diar)
    def summ():
        e = [dict(text='We moeten de begroting vrijdag afronden', wall=time.time(), spk=None, mark=False)]
        if not insights.action_items(e): raise RuntimeError('actiepunt niet herkend')
        return 'actiepunten herkend'
    check('samenvatting', summ)
    check('sneltoetsen', lambda: hotkeys.normalize('ctrl + alt + s'))
    check('geen pip-aanroep in geinstalleerde versie', lambda: 'ok' if (not FROZEN or _pip_blocked()) else (_ for _ in ()).throw(RuntimeError('pip niet geblokkeerd')))
    text = f'Live Ondertitels {VERSION} zelftest ({"geinstalleerd" if FROZEN else "bronversie"})\n' + '\n'.join(out) + f'\nRESULTAAT: {"GESLAAGD" if ok[0] else "MISLUKT"}\n'
    (APPDIR / 'selftest.txt').write_text(text, 'utf-8'); print(text); sys.exit(0 if ok[0] else 1)

def _pip_blocked():
    try: _pip('--version'); return False
    except RuntimeError: return True

def main():
    if '--selftest' in sys.argv: selftest()
    if '--prefetch' in sys.argv:
        name = sys.argv[sys.argv.index('--prefetch') + 1]
        print(f'Spraakmodel "{name}" downloaden (eenmalig)…')
        ensure_model(name, lambda f: print(f'\r  {int(f * 100)}%', end='', flush=True)); print('\nKlaar.'); return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)                                        # scherpe tekst
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LiveOndertitels.App')   # eigen icoon in de taakbalk
    except Exception: pass
    boost_priority()
    import multiprocessing; multiprocessing.freeze_support()
    import tkinter as tk
    root = tk.Tk(); App(root); root.mainloop()

if __name__ == '__main__':
    main()
