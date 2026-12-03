"""Live Ondertitels - ondertitelt al het geluid van je pc (Windows), gratis en lokaal.
Spraakherkenning: faster-whisper (CTranslate2, CPU int8). Geluid: WASAPI loopback."""
import os, sys, re, gc, json, time, queue, shutil, types, threading, traceback, subprocess, urllib.request, urllib.parse
from pathlib import Path
import numpy as np

VERSION = '1.0.0'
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
KEEP_OPTIONS = [(0, 'Uit'), (1, '1 min'), (3, '3 min'), (10, '10 min'), (30, '30 min')]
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

def build_txt(entries):
    out = [f'Live Ondertitels · transcript · {time.strftime("%d-%m-%Y %H:%M")}', '']
    for e in entries:
        out.append(f'[{time.strftime("%H:%M:%S", time.localtime(e["wall"]))}] {e["text"]}')
        if e.get('tr'): out.append(f'           ↳ {e["tr"]}')
    return '\n'.join(out) + '\n'

def build_srt(entries):
    if not entries: return ''
    base = entries[0]['t0']; out = []
    for i, e in enumerate(entries):
        start = max(0.0, e['t0'] - base); end = max(e['t1'] - base, start + 1.0)
        if i + 1 < len(entries): end = min(end, max(start + 0.4, entries[i + 1]['t0'] - base - 0.05))
        out.append(f'{i + 1}\n{srt_time(start)} --> {srt_time(end)}\n{e["text"]}' + (f'\n{e["tr"]}' if e.get('tr') else '') + '\n')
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

def load_model(name):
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
    threads = 6 if cores >= 12 else 4                                      # meer threads = meer geheugen, nauwelijks sneller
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
    def __init__(self, model, device, source, emit):
        super().__init__(daemon=True)
        self.model, self.device, self.source, self.emit = model, device, source, emit
        self.beam = 3 if device == 'GPU' else 1
        self.lock = threading.Lock(); self.audio = np.zeros(0, np.float32)
        self.offset = 0.0; self.total = 0; self.passed = 0; self.last_voice = 0; self.voiced = 0
        self.hyp = HypothesisBuffer(); self.pending = False; self.running = True
        self.lang = None if source == 'auto' else source        # vastgezette taal
        self.cand = None; self.cand_n = 0; self.low_conf = 0
        self.level = 0.0; self.last_ms = 400; self.trimmed = False

    def feed(self, a):                                  # aangeroepen door de audiothread
        if len(a) == 0: return
        r = float(np.sqrt(np.mean(a * a)))
        self.level = max(r, self.level * 0.85)
        with self.lock:
            self.audio = np.concatenate([self.audio, a]); self.total += len(a)
            if r > SILENCE_RMS: self.last_voice = self.total; self.voiced += len(a)

    def _detect(self, info, nwords, voiced_secs):
        """Automatische taalherkenning: alleen de talen uit de lijst, pas vastzetten als twee rondes het eens zijn."""
        probs = getattr(info, 'all_language_probs', None)
        if not probs or nwords < 3 or voiced_secs < 1.5: return
        allowed = [(l, p) for l, p in probs if l in ALLOWED]
        tot = sum(p for _, p in allowed) or 1.0
        best, p = max(allowed, key=lambda x: x[1])
        if p / tot < 0.7: self.cand = None; self.cand_n = 0; return
        if best == self.cand: self.cand_n += 1
        else: self.cand, self.cand_n = best, 1
        if self.cand_n >= 2:
            self.lang = best; log('taal vastgezet:', best)

    def _transcribe(self, audio, prompt, voiced_secs):
        segs, info = self.model.transcribe(
            audio, language=self.lang, beam_size=self.beam, best_of=1, temperature=0.0,
            condition_on_previous_text=False, initial_prompt=prompt or None,
            word_timestamps=True, vad_filter=False)
        words, probs = [], []
        for sg in segs:
            if sg.no_speech_prob > 0.8 and sg.avg_logprob < -0.8: continue
            for w in (sg.words or []):
                words.append((w.start, w.end, w.word)); probs.append(getattr(w, 'probability', 1.0))
        if words and any(re.search(p, ' '.join(w[2] for w in words), re.I) for p in BAD): words, probs = [], []
        decided = self.source != 'auto' or self.lang is not None
        if self.source == 'auto':
            if self.lang is None: self._detect(info, len(words), voiced_secs)
            elif probs:                                     # taal gewisseld? dan opnieuw bepalen
                self.low_conf = self.low_conf + 1 if sum(probs) / len(probs) < 0.45 else 0
                if self.low_conf >= 3: self.lang = None; self.cand = None; self.cand_n = 0; self.low_conf = 0
        return words, decided

    def _pass(self):
        with self.lock:
            audio = self.audio.copy(); offset = self.offset; self.passed = self.total
            voiced_secs = self.voiced / SR
        prompt = ' '.join(w[2].strip() for w in self.hyp.committed if w[1] <= offset + 0.01)[-200:]
        t0 = time.time()
        words, decided = self._transcribe(audio, prompt, voiced_secs)
        ms = int((time.time() - t0) * 1000); self.last_ms = ms
        if not decided:
            # taal nog niet zeker: alleen grijze voorlopige tekst, nog niets definitief maken
            self._send([], [(0, 0, w[2]) for w in words], ms, len(audio) / SR); return
        self.hyp.insert(words, offset)
        commit = self.hyp.flush()
        self._send(commit, self.hyp.buffer, ms, len(audio) / SR)
        secs = len(audio) / SR
        if secs > MAX_BUF:                      # knip bij het einde van een definitieve zin
            inbuf = [w for w in self.hyp.committed if w[1] > offset]
            cut = None
            for w in reversed(inbuf):
                if re.search(r'[.!?…]$', w[2].strip()): cut = w[1]; break
            if cut is None and inbuf and secs > MAX_BUF + 3: cut = inbuf[-1][1]
            if cut is not None: self._cut(cut)

    def _cut(self, t):
        with self.lock:
            k = int((t - self.offset) * SR)
            if 0 < k <= len(self.audio): self.audio = self.audio[k:]; self.offset = t

    def _send(self, commit, tent, ms, secs, final=False):
        self.emit(('words', [(w[0], w[1], w[2].strip()) for w in commit], ' '.join(w[2].strip() for w in tent),
                   ms, secs, self.lang, final))

    def run(self):
        while self.running:
            time.sleep(0.04)
            try:
                chunk = int(max(0.3, min(0.8, self.last_ms / 1000 * 0.9)) * SR)   # sneller ritme als je pc snel is
                with self.lock: total, voice = self.total, self.last_voice
                new, silent = total - self.passed, total - voice
                if voice > self.passed and new >= chunk:
                    self.trimmed = False; self._pass(); self.pending = True
                elif self.pending and silent >= END_SILENCE:
                    if self.passed - voice < 0.6 * SR: self._pass()          # nog niet met stilte erna gehoord: bevestigen
                    rest = self.hyp.complete()                                 # einde zin: alles afronden
                    self._send(rest, [], 0, 0, True)
                    with self.lock: self.audio = np.zeros(0, np.float32); self.offset = self.total / SR; self.voiced = 0
                    self.pending = False
                if silent > 10 * SR and self.source == 'auto': self.lang = None; self.cand = None; self.cand_n = 0
                if not self.pending and silent > 8 * SR and not self.trimmed:  # lange stilte: geheugen teruggeven aan Windows
                    self.trimmed = True; trim_memory()
                if not self.pending and silent > 2 * SR:                       # stilte: buffer klein houden
                    with self.lock:
                        if len(self.audio) > SR: self.audio = self.audio[-SR:]; self.offset = (self.total - len(self.audio)) / SR
                        self.voiced = 0
            except Exception:
                log(traceback.format_exc()); self.emit(('status', 'Fout bij herkennen (zie log.txt)', 'err'))

class Translator(threading.Thread):
    """Vertaalt op de achtergrond, alleen de laatste tekst telt (nooit een achterstand)."""
    def __init__(self, target, emit):
        super().__init__(daemon=True); self.target, self.emit = target, emit
        self.ev = threading.Event(); self.req = None; self.running = True; self.last = None
    def ask(self, text, src): self.req = (text, src); self.ev.set()
    def run(self):
        while self.running:
            self.ev.wait(); self.ev.clear()
            req, self.req = self.req, None
            if not req or req == self.last: continue
            self.last = req; text, src = req
            out = text if src == self.target else translate(text, src, self.target)
            self.emit(('translated', out))
            time.sleep(0.25)

# ---------------------------------------------------------------- interface
BG, CARD, CARD2, FG, MUTED = '#14141f', '#1e1e2e', '#2a2a3d', '#f1f0ff', '#9a99b3'
ACC, ACC_D, GOOD, WARN, ERR = '#6d5efc', '#5b4de0', '#22c55e', '#f59e0b', '#ef4444'

class Seg:
    """Keuzeknoppen naast elkaar (zoals een schakelaar), met titel en een kleine regel eronder."""
    def __init__(self, tk, parent, options, on_change, compact=False):
        self.tk, self.on_change, self.value, self.items = tk, on_change, None, {}
        self.frame = tk.Frame(parent, bg=CARD)
        for i, (val, title, sub) in enumerate(options):
            f = tk.Frame(self.frame, bg=CARD2, cursor='hand2', highlightthickness=2, highlightbackground=CARD2)
            t = tk.Label(f, text=title, bg=CARD2, fg=FG, font=('Segoe UI', 10, 'bold'), cursor='hand2')
            s = tk.Label(f, text=sub, bg=CARD2, fg=MUTED, font=('Segoe UI', 8), cursor='hand2')
            t.pack(padx=8, pady=(7, 0)); s.pack(padx=8, pady=(0, 7))
            if compact: s.pack_forget(); t.pack_configure(pady=7)
            f.grid(row=0, column=i, sticky='nsew', padx=(0 if i == 0 else 6, 0)); self.frame.columnconfigure(i, weight=1, uniform='s')
            for w in (f, t, s): w.bind('<Button-1>', lambda e, v=val: self.click(v))
            self.items[val] = (f, t, s)
        self.enabled = True
    def click(self, v):
        if self.enabled: self.set(v); self.on_change(v)
    def set(self, v):
        self.value = v
        for val, (f, t, s) in self.items.items():
            sel = val == v
            c = '#35305f' if sel else CARD2
            f.configure(bg=c, highlightbackground=ACC if sel else CARD2); t.configure(bg=c, fg='#fff' if sel else FG); s.configure(bg=c)
    def sub(self, v, text, color=MUTED): self.items[v][2].configure(text=text, fg=color)
    def lock(self, on):
        self.enabled = not on
        for f, t, s in self.items.values():
            for w in (f, t, s): w.configure(cursor='arrow' if on else 'hand2')
        self.frame.configure()

class App:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk, self.root = tk, ttk, root
        self.cfg = {'source': 'Automatisch', 'target': 'Uit (geen vertaling)', 'model': 'base', 'size': 'Normaal', 'cx': None, 'by': None, 'keep': 3, 'wipe_on_stop': False}
        try: self.cfg.update(json.loads(CONFIG.read_text('utf-8')))
        except Exception: pass
        if self.cfg['model'] not in MAIN_MODELS: self.cfg['model'] = 'base'
        self.q = queue.Queue(); self.rec = self.loop = self.tr = None; self.running = False; self.hide_job = None
        self.target = 'none'; self.device = ''; self.busy = False
        self.done = []; self.cur = []; self.tent = ''; self.downloaded = {}; self.dl_threads = set()
        self.hist = []; self.sent = []; self.tab = 'main'; self.tick = 0   # transcript staat alleen in het geheugen
        root.title('Live Ondertitels'); root.configure(bg=BG); root.resizable(False, False)
        try: root.iconbitmap(str(BASE / 'icon.ico'))
        except Exception:
            try: self.icon_img = tk.PhotoImage(file=str(BASE / 'icon.png')); root.iconphoto(True, self.icon_img)
            except Exception: pass
        self._style(); self._build(); self._overlay()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(60, self.poll)
        threading.Thread(target=self.startup, daemon=True).start()

    # ---------- stijl
    def _style(self):
        s = self.ttk.Style(self.root); s.theme_use('clam')
        s.configure('TCombobox', fieldbackground=CARD2, background=CARD2, foreground=FG, arrowcolor=FG, bordercolor=CARD2,
                    lightcolor=CARD2, darkcolor=CARD2, padding=7, selectbackground=CARD2, selectforeground=FG)
        s.map('TCombobox', fieldbackground=[('readonly', CARD2), ('disabled', CARD)], foreground=[('readonly', FG), ('disabled', MUTED)],
              selectbackground=[('readonly', CARD2)], selectforeground=[('readonly', FG)], bordercolor=[('focus', ACC)])
        s.configure('Horizontal.TProgressbar', troughcolor=CARD2, background=ACC, bordercolor=CARD2, lightcolor=ACC, darkcolor=ACC, thickness=8)
        self.root.option_add('*TCombobox*Listbox.background', CARD2); self.root.option_add('*TCombobox*Listbox.foreground', FG)
        self.root.option_add('*TCombobox*Listbox.selectBackground', ACC)

    def label(self, parent, text, size=9, color=MUTED, bold=False, bg=None, **kw):
        return self.tk.Label(parent, text=text, bg=bg or parent['bg'], fg=color, font=('Segoe UI', size, 'bold' if bold else 'normal'), **kw)

    def button(self, parent, text, cmd, bg=ACC, fg='white', size=10, pady=8, padx=14):
        return self.tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=ACC_D, activeforeground='white',
                              relief='flat', bd=0, highlightthickness=0, font=('Segoe UI', size, 'bold'), pady=pady, padx=padx, cursor='hand2')

    def card(self, parent, title=None):
        c = self.tk.Frame(parent, bg=CARD, padx=14, pady=12); c.pack(fill='x', pady=(0, 10))
        if title: self.label(c, title.upper(), 8, MUTED, True).pack(anchor='w', pady=(0, 6))
        return c

    # ---------- opbouw
    def _build(self):
        tk, ttk = self.tk, self.ttk
        W = 500
        outer = tk.Frame(self.root, bg=BG, padx=18, pady=16); outer.pack()
        head = tk.Frame(outer, bg=BG); head.pack(fill='x', pady=(0, 12))
        try: self.logo = tk.PhotoImage(file=str(BASE / 'icon.png')).subsample(5, 5); tk.Label(head, image=self.logo, bg=BG).pack(side='left', padx=(0, 12))
        except Exception: pass
        tt = tk.Frame(head, bg=BG); tt.pack(side='left')
        self.label(tt, 'Live Ondertitels', 16, FG, True, BG).pack(anchor='w')
        self.label(tt, 'Al het geluid van je pc · lokaal en gratis', 9, MUTED, False, BG).pack(anchor='w')
        self.chip = tk.Label(head, text='●  Gestopt', bg=CARD, fg=MUTED, font=('Segoe UI', 9, 'bold'), padx=10, pady=4); self.chip.pack(side='right')

        tabs = tk.Frame(outer, bg=BG); tabs.pack(fill='x', pady=(0, 10))
        self.tabbtn = {}
        for key, txt in (('main', 'Ondertitels'), ('transcript', 'Transcript'), ('storage', 'Opslag & modellen')):
            b = tk.Label(tabs, text=txt, bg=BG, fg=MUTED, font=('Segoe UI', 10, 'bold'), padx=4, pady=6, cursor='hand2')
            b.pack(side='left', padx=(0, 18)); b.bind('<Button-1>', lambda e, k=key: self.show_tab(k)); self.tabbtn[key] = b
        self.pages = {k: tk.Frame(outer, bg=BG) for k in ('main', 'transcript', 'storage')}
        for f in self.pages.values(): tk.Frame(f, width=W, height=0, bg=BG).pack()   # houdt het venster even breed

        # --- tab: ondertitels
        p = self.pages['main']
        c = self.card(p, 'Taal')
        row = tk.Frame(c, bg=CARD); row.pack(fill='x')
        left = tk.Frame(row, bg=CARD); left.pack(side='left', fill='x', expand=True)
        right = tk.Frame(row, bg=CARD); right.pack(side='left', fill='x', expand=True, padx=(10, 0))
        self.label(left, 'Gesproken taal', 9, MUTED).pack(anchor='w', pady=(0, 3))
        self.label(right, 'Vertalen naar', 9, MUTED).pack(anchor='w', pady=(0, 3))
        self.vars = {}; self.combos = []
        for key, parent, values in (('source', left, LANGS), ('target', right, TARGETS)):
            v = tk.StringVar(value=self.cfg[key]); self.vars[key] = v
            cb = ttk.Combobox(parent, textvariable=v, values=list(values), state='readonly', width=18)
            cb.pack(fill='x'); self.combos.append(cb); cb.bind('<<ComboboxSelected>>', lambda e, k=key: self.changed(k, self.vars[k].get()))
        self.label(c, 'Tip: kies je taal als je die weet. Dat is sneller en nauwkeuriger dan Automatisch.', 8, MUTED, wraplength=W - 40, justify='left').pack(anchor='w', pady=(8, 0))

        c = self.card(p, 'Kwaliteit')
        self.model_seg = Seg(tk, c, [(k, INFO[k]['title'], '') for k in MAIN_MODELS], lambda v: self.changed('model', v))
        self.model_seg.frame.pack(fill='x'); self.model_seg.set(self.cfg['model'])
        self.model_hint = self.label(c, '', 8, MUTED, wraplength=W - 40, justify='left'); self.model_hint.pack(anchor='w', pady=(8, 0))

        c = self.card(p, 'Weergave')
        self.size_seg = Seg(tk, c, [(k, k, '') for k in SIZES], lambda v: self.changed('size', v), compact=True)
        self.size_seg.frame.pack(fill='x'); self.size_seg.set(self.cfg['size'])
        r = tk.Frame(c, bg=CARD); r.pack(fill='x', pady=(8, 0))
        self.label(r, 'Sleep de ondertitels met je muis naar een andere plek.', 8, MUTED).pack(side='left')
        lnk = self.label(r, 'Reset positie', 8, ACC, True); lnk.pack(side='right'); lnk.configure(cursor='hand2')
        lnk.bind('<Button-1>', lambda e: (self.cfg.update(cx=None, by=None), self.save()))

        self.btn = self.button(p, 'Start ondertitels', self.toggle, size=12, pady=11); self.btn.pack(fill='x', pady=(2, 8))
        self.meter = tk.Canvas(p, height=6, bg=CARD2, highlightthickness=0); self.meter.pack(fill='x')
        self.bar = self.meter.create_rectangle(0, 0, 0, 6, fill=GOOD, width=0)
        self.status = self.label(p, 'Klaar om te starten.', 9, MUTED, wraplength=W, justify='left'); self.status.pack(anchor='w', pady=(6, 0))
        self.stats = self.label(p, '', 8, MUTED, wraplength=W, justify='left'); self.stats.pack(anchor='w')

        # --- tab: transcript
        p = self.pages['transcript']
        c = self.card(p, 'Hoe lang bewaren?')
        self.keep_seg = Seg(tk, c, [(v, t, '') for v, t in KEEP_OPTIONS], lambda v: self.set_keep(v), compact=True)
        self.keep_seg.frame.pack(fill='x'); self.keep_seg.set(self.cfg['keep'])
        self.keep_hint = self.label(c, '', 8, MUTED, wraplength=W - 40, justify='left'); self.keep_hint.pack(anchor='w', pady=(8, 0))
        self.wipe_var = tk.BooleanVar(value=self.cfg['wipe_on_stop'])
        tk.Checkbutton(c, text='Alles ook meteen wissen zodra ik op Stop druk', variable=self.wipe_var, command=lambda: self.changed('wipe_on_stop', self.wipe_var.get()),
                       bg=CARD, fg=FG, selectcolor=CARD2, activebackground=CARD, activeforeground=FG, font=('Segoe UI', 9), bd=0, highlightthickness=0).pack(anchor='w', pady=(6, 0))
        c = self.card(p, 'Laatste zinnen')
        box = tk.Frame(c, bg=CARD2); box.pack(fill='x')
        self.hist_txt = tk.Text(box, height=11, width=52, bg=CARD2, fg=FG, bd=0, highlightthickness=0, wrap='word', padx=10, pady=8,
                                font=('Segoe UI', 9), state='disabled', cursor='arrow')
        self.hist_txt.tag_configure('time', foreground=MUTED); self.hist_txt.tag_configure('tr', foreground='#b9b3ff')
        sb = tk.Scrollbar(box, command=self.hist_txt.yview, bg=CARD2, troughcolor=CARD2, bd=0, highlightthickness=0, width=10)
        self.hist_txt.configure(yscrollcommand=sb.set); sb.pack(side='right', fill='y'); self.hist_txt.pack(side='left', fill='both', expand=True)
        r = tk.Frame(p, bg=BG); r.pack(fill='x')
        self.button(r, 'Kopieer', self.copy_hist, size=9, pady=7).pack(side='left')
        self.button(r, 'Opslaan als…', self.save_hist, bg=CARD2, fg=FG, size=9, pady=7).pack(side='left', padx=8)
        self.button(r, 'Wis nu', self.clear_hist, bg=CARD2, fg=FG, size=9, pady=7).pack(side='left')
        self.hist_info = self.label(r, '', 8, MUTED); self.hist_info.pack(side='right')
        self.update_keep_hint()

        # --- tab: opslag
        p = self.pages['storage']
        c = self.card(p, 'Hoeveel ruimte kost dit?')
        self.sum_models = self.label(c, 'Spraakmodellen: …', 11, FG, True); self.sum_models.pack(anchor='w')
        self.sum_prog = self.label(c, 'Programma-onderdelen: …', 11, FG, True); self.sum_prog.pack(anchor='w', pady=(2, 0))
        self.sum_ram = self.label(c, 'Geheugen (RAM) nu: …', 11, FG, True); self.sum_ram.pack(anchor='w', pady=(2, 0))
        self.label(c, 'Alles wordt maar één keer gedownload en daarna bewaard. Zonder internet werkt de app gewoon; '
                      'alleen vertalen gebruikt een paar kB internet per zin. Er wordt nooit iets gedownload zonder dat je het ziet.',
                   8, MUTED, wraplength=W - 40, justify='left').pack(anchor='w', pady=(8, 0))
        c = self.card(p, 'Modellen')
        self.rows = {}
        for k, title, short, mb, desc in MODEL_INFO:
            r = tk.Frame(c, bg=CARD); r.pack(fill='x', pady=3)
            txt = tk.Frame(r, bg=CARD); txt.pack(side='left', fill='x', expand=True)
            self.label(txt, f'{title}', 10, FG, True).pack(anchor='w')
            st = self.label(txt, '', 8, MUTED, wraplength=W - 190, justify='left'); st.pack(anchor='w')
            pb = ttk.Progressbar(r, length=90, mode='determinate', maximum=100)
            b = self.button(r, 'Downloaden', lambda k=k: self.model_action(k), bg=CARD2, fg=FG, size=9, pady=5, padx=10)
            b.pack(side='right')
            self.rows[k] = dict(status=st, btn=b, pb=pb, frame=r)
        self.extra_card = self.card(p, 'Opruimen'); self.extra_card.pack_forget()
        self.extra_rows = {}
        for key, title in (('old', 'Oude kopie van een vorige versie'), ('pip', 'Installatiebestanden van pip')):
            r = tk.Frame(self.extra_card, bg=CARD); self.extra_rows[key] = r
            txt = tk.Frame(r, bg=CARD); txt.pack(side='left', fill='x', expand=True)
            self.label(txt, title, 10, FG, True).pack(anchor='w')
            lab = self.label(txt, '', 8, MUTED, wraplength=W - 190, justify='left'); lab.pack(anchor='w')
            b = self.button(r, 'Opruimen', lambda k=key: self.cleanup(k), bg=CARD2, fg=FG, size=9, pady=5, padx=10); b.pack(side='right')
            self.extra_rows[key + '_label'] = lab
        r = tk.Frame(p, bg=BG); r.pack(fill='x'); self.store_btns = r
        self.button(r, 'Open modellen-map', lambda: (MODELS_DIR.mkdir(parents=True, exist_ok=True), self.open_dir(MODELS_DIR)), bg=CARD2, fg=FG, size=9, pady=6).pack(side='left')
        self.button(r, 'Open programma-map', lambda: self.open_dir(INSTALL_DIR), bg=CARD2, fg=FG, size=9, pady=6).pack(side='left', padx=8)
        foot = tk.Frame(p, bg=BG); foot.pack(fill='x', pady=(10, 0))
        self.label(foot, f'Versie {VERSION} · open source (MIT)', 8, MUTED, False, BG).pack(side='left')
        lk = self.label(foot, 'Licenties en bronvermelding', 8, ACC, True, BG); lk.pack(side='right'); lk.configure(cursor='hand2')
        lk.bind('<Button-1>', lambda e: self.open_dir(BASE / 'THIRD_PARTY_NOTICES.txt'))
        self.show_tab('main')

    def show_tab(self, k):
        for key, f in self.pages.items(): f.pack_forget()
        self.pages[k].pack(fill='x')
        for key, b in self.tabbtn.items(): b.configure(fg=FG if key == k else MUTED)
        self.tab = k
        if k == 'storage': threading.Thread(target=self.refresh_storage, daemon=True).start()
        if k == 'transcript': self.render_hist()

    def open_dir(self, p):
        try: os.startfile(str(p))
        except Exception: pass

    # ---------- opslag
    def startup(self):
        if (BASE / 'runtime' / 'venv').exists() and not (BASE / 'runtime' / 'slim.ok').exists():
            self.q.put(('status', 'Eenmalig opruimen van overbodige onderdelen (ca. 170 MB)…', 'info'))
            if slim_upgrade(): self.q.put(('status', 'Opgeruimd: ca. 170 MB vrijgemaakt.', 'ok'))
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
        self.sum_models.configure(text=f'Spraakmodellen: {fmt_mb(total)}')
        self.sum_prog.configure(text=f'Programma-onderdelen: {fmt_mb(prog)}')
        self.sum_ram.configure(text=f'Geheugen (RAM) nu: {ram_mb():.0f} MB')
        for key, size, txt in (('old', old, 'Staat dubbel op je pc, de app gebruikt het niet meer. Kan veilig weg.'),
                               ('pip', pipc if pipc > 5e6 else 0, 'Kopieën van de installatie. De app heeft ze niet meer nodig.')):
            self.extra_rows[key].pack_forget()
            if size > 0:
                self.extra_rows[key + '_label'].configure(text=f'{fmt_mb(size)} · {txt}'); self.extra_rows[key].pack(fill='x', pady=3)
        self.extra_card.pack_forget()
        if old > 0 or pipc > 5e6: self.extra_card.pack(fill='x', pady=(0, 10), before=self.store_btns)
        for k, (ok, size) in info.items():
            row = self.rows[k]
            if k in self.dl_threads: continue
            row['pb'].pack_forget()
            if ok:
                row['status'].configure(text=f'✓ Op je pc · {fmt_mb(size)}', fg=GOOD)
                row['btn'].configure(text='Verwijderen', bg=CARD2, fg=FG, state='normal')
            else:
                row['status'].configure(text=f'Niet gedownload · ± {INFO[k]["mb"]} MB · {INFO[k]["desc"]}', fg=MUTED)
                row['btn'].configure(text='Downloaden', bg=ACC, fg='white', state='normal')
            row['btn'].pack(side='right')
        for k in MAIN_MODELS:
            ok = self.downloaded.get(k)
            self.model_seg.sub(k, '✓ op je pc' if ok else f'± {INFO[k]["mb"]} MB', GOOD if ok else MUTED)
        self.update_hint()
        extra = (old if old > 0 else 0) + (pipc if pipc > 5e6 else 0)
        if extra > 0 and not self.running and not self.busy:
            self.set_status(f'Tip: {fmt_mb(extra)} aan overbodige bestanden kan weg (tabblad Opslag & modellen → Opruimen).')

    def cleanup(self, key):
        from tkinter import messagebox
        what = 'de oude kopie van de modellen' if key == 'old' else 'de bewaarde installatiebestanden van pip'
        if not messagebox.askyesno('Opruimen', f'Wil je {what} verwijderen?\n\nDe app blijft gewoon werken.'): return
        def work():
            (purge_old if key == 'old' else purge_pip_cache)(); self.refresh_storage()
        threading.Thread(target=work, daemon=True).start()

    def update_hint(self):
        k = self.cfg['model']; ok = self.downloaded.get(k)
        txt = INFO[k]['desc'] + '. '
        txt += 'Staat al op je pc, geen download nodig.' if ok else f'Wordt bij de eerste keer gedownload (± {INFO[k]["mb"]} MB) en daarna bewaard.'
        self.model_hint.configure(text=txt)

    def model_action(self, k):
        from tkinter import messagebox
        if self.running and k == self.cfg['model'] and self.downloaded.get(k):
            messagebox.showinfo('Model in gebruik', 'Stop eerst de ondertitels voordat je dit model verwijdert.'); return
        if self.downloaded.get(k):
            if messagebox.askyesno('Model verwijderen', f'"{INFO[k]["title"]}" van je pc verwijderen? Je kunt het later opnieuw downloaden.'):
                delete_model(k); threading.Thread(target=self.refresh_storage, daemon=True).start()
            return
        self.start_download(k)

    def start_download(self, k, then=None):
        row = self.rows[k]; self.dl_threads.add(k)
        row['btn'].configure(state='disabled', text='Bezig…'); row['pb'].pack(side='right', padx=8); row['status'].configure(text='Downloaden…', fg=MUTED)
        def work():
            try:
                ensure_model(k, lambda f: self.q.put(('dlprogress', k, f)))
                self.q.put(('dldone', k, None, then))
            except Exception as e:
                log(traceback.format_exc()); self.q.put(('dldone', k, str(e), then))
        threading.Thread(target=work, daemon=True).start()

    # ---------- overlay
    def _overlay(self):
        import tkinter.font as tkfont
        tk = self.tk
        self.ov = tk.Toplevel(self.root); self.ov.withdraw(); self.ov.overrideredirect(True)
        self.ov.attributes('-topmost', True); self.ov.attributes('-alpha', 0.92); self.ov.configure(bg='#0c0c12')
        self.font = tkfont.Font(family='Segoe UI Semibold', size=16)
        self.txt = tk.Text(self.ov, bg='#0c0c12', fg='white', bd=0, highlightthickness=0, wrap='word', height=1, width=20,
                           padx=18, pady=8, cursor='arrow', takefocus=0, font=self.font, state='disabled', spacing1=2, spacing3=2)
        self.txt.tag_configure('c', foreground='#ffffff', justify='center')
        self.txt.tag_configure('t', foreground='#9a9ab4', justify='center')
        self.txt.pack(); self.apply_size()
        for w in (self.ov, self.txt):
            w.bind('<ButtonPress-1>', lambda e: setattr(self, '_d', (e.x_root - self.ov.winfo_x(), e.y_root - self.ov.winfo_y())))
            w.bind('<B1-Motion>', lambda e: self.ov.geometry(f'+{e.x_root - self._d[0]}+{e.y_root - self._d[1]}'))
            w.bind('<ButtonRelease-1>', lambda e: self.save_pos())

    def apply_size(self):
        self.font.configure(size=int(SIZES.get(self.cfg['size'], 28) * 0.7))
        self.maxchars = max(24, int(self.root.winfo_screenwidth() * 0.68 / max(1, self.font.measure('0'))))

    def render(self, committed, tentative):
        total = len(committed) + len(tentative) + 1
        self.txt.configure(state='normal'); self.txt.delete('1.0', 'end')
        self.txt.configure(width=min(self.maxchars, max(14, total + 2)))
        if committed: self.txt.insert('end', committed, 'c')
        if tentative: self.txt.insert('end', (' ' if committed else '') + tentative, 't')
        self.txt.update_idletasks()
        lines = self.txt.count('1.0', 'end-1c', 'displaylines')
        self.txt.configure(height=max(1, min(3, lines[0] if lines else 1)), state='disabled')
        self.ov.deiconify(); self.ov.attributes('-topmost', True); self.place_overlay()
        if self.hide_job: self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(4500, self.clear_caption)

    def place_overlay(self):
        self.ov.update_idletasks()
        w, h = self.ov.winfo_reqwidth(), self.ov.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        cx = self.cfg.get('cx') if self.cfg.get('cx') is not None else sw // 2
        by = self.cfg.get('by') if self.cfg.get('by') is not None else int(sh * 0.9)
        self.ov.geometry(f'+{max(0, int(cx - w / 2))}+{max(0, int(by - h))}')

    def clear_caption(self):
        self.ov.withdraw(); self.done = []; self.cur = []; self.tent = ''

    def line_text(self):
        limit = self.maxchars * 2 - 4
        cur = ' '.join(self.cur); prev = self.done[-1] if self.done else ''
        committed = (prev + ' ' + cur).strip() if len(prev) + len(cur) + len(self.tent) + 1 <= limit else cur
        words = committed.split(' ')
        while len(committed) + len(self.tent) + 1 > limit and len(words) > 1:
            words.pop(0); committed = ' '.join(words)
        return committed, self.tent

    def on_words(self, commit, tent, ms, secs, lang, final=False):
        for a_, b_, w in commit:
            self.cur.append(w); self.sent.append((a_, b_, w))
            ends = bool(re.search(r'[.!?…]$', w))
            if ends and len(self.cur) >= 3: self.done = [' '.join(self.cur)]; self.cur = []
            if (ends and len(self.sent) >= 3) or len(self.sent) >= 30: self.close_sentence(lang)
        if final:                                        # pauze: wat nog openstond is nu een afgeronde zin
            if self.cur: self.done = [' '.join(self.cur)]; self.cur = []
            self.close_sentence(lang)
        self.tent = tent
        committed, tentative = self.line_text()
        if ms:
            names = {v: k for k, v in LANGS.items()}
            who = f' · taal: {names.get(lang, lang)}' if lang and LANGS.get(self.vars['source'].get()) == 'auto' else ''
            hint = '  ·  Duurt lang: kies "Snel"' if self.device == 'CPU' and ms > 2500 else ''
            self.stats.configure(text=f'{self.device}: herkenning {ms / 1000:.1f} s{who} · RAM {ram_mb():.0f} MB{hint}')
        if self.target != 'none' and self.tr:
            if committed or tentative: self.tr.ask((committed + ' ' + tentative).strip(), lang or 'auto')
        elif committed or tentative: self.render(committed, tentative)

    # ---------- transcript (alleen in het geheugen)
    def set_keep(self, v):
        self.cfg['keep'] = v; self.save(); self.prune_hist(); self.update_keep_hint(); self.render_hist()

    def update_keep_hint(self):
        k = self.cfg['keep']
        self.keep_hint.configure(text='Er wordt niets bewaard.' if k == 0 else
            f'Alleen in het geheugen, nooit op schijf. Zinnen ouder dan {k} min verdwijnen vanzelf en alles is weg als je de app sluit. '
            'Pas als jij op "Opslaan als…" klikt ontstaat er een bestand.')

    def close_sentence(self, lang):
        words, self.sent = self.sent, []
        text = ' '.join(w[2] for w in words).strip()
        if not text or self.cfg['keep'] <= 0: return
        e = dict(t0=words[0][0], t1=words[-1][1], wall=time.time(), text=text, tr=None)
        self.hist.append(e); self.prune_hist()
        if self.target != 'none':
            threading.Thread(target=lambda: e.__setitem__('tr', translate(text, lang or 'auto', self.target)), daemon=True).start()

    def prune_hist(self):
        keep = self.cfg['keep']
        if keep <= 0: self.hist = []; return
        cutoff = time.time() - keep * 60
        self.hist = [e for e in self.hist if e['wall'] >= cutoff]

    def render_hist(self):
        if self.tab != 'transcript': return
        self.prune_hist(); entries = list(self.hist)
        t = self.hist_txt; at_end = t.yview()[1] >= 0.98
        t.configure(state='normal'); t.delete('1.0', 'end')
        if not entries:
            t.insert('end', 'Nog niets bewaard. Zodra er gesproken wordt, verschijnen de zinnen hier.', 'time')
        for e in entries:
            t.insert('end', time.strftime('%H:%M:%S  ', time.localtime(e['wall'])), 'time'); t.insert('end', e['text'] + '\n')
            if e.get('tr'): t.insert('end', '            ↳ ' + e['tr'] + '\n', 'tr')
        t.configure(state='disabled')
        if at_end: t.yview_moveto(1.0)
        if entries:
            mins = (time.time() - entries[0]['wall']) / 60
            self.hist_info.configure(text=f'{len(entries)} zinnen · {mins:.1f} min')
        else: self.hist_info.configure(text='')

    def copy_hist(self):
        self.prune_hist()
        if not self.hist: self.hist_info.configure(text='Niets om te kopiëren'); return
        self.root.clipboard_clear(); self.root.clipboard_append(build_txt(self.hist)); self.root.update()
        self.hist_info.configure(text='Gekopieerd ✓')

    def save_hist(self):
        from tkinter import filedialog
        self.prune_hist()
        if not self.hist: self.hist_info.configure(text='Niets om op te slaan'); return
        path = filedialog.asksaveasfilename(title='Transcript opslaan', defaultextension='.txt', initialfile='transcript ' + time.strftime('%Y-%m-%d %H-%M'),
                                            filetypes=[('Tekstbestand', '*.txt'), ('Ondertitelbestand (SRT)', '*.srt')])
        if not path: return
        try:
            data = build_srt(self.hist) if path.lower().endswith('.srt') else build_txt(self.hist)
            Path(path).write_text(data, 'utf-8'); self.hist_info.configure(text='Opgeslagen ✓')
        except Exception as e: self.hist_info.configure(text=f'Mislukt: {e}'[:50])

    def clear_hist(self):
        self.hist = []; self.sent = []; self.render_hist()

    # ---------- instellingen
    def save_pos(self):
        self.cfg['cx'] = self.ov.winfo_x() + self.ov.winfo_width() // 2; self.cfg['by'] = self.ov.winfo_y() + self.ov.winfo_height(); self.save()
    def save(self):
        try: CONFIG.write_text(json.dumps(self.cfg), 'utf-8')
        except Exception: pass
    def changed(self, k, v):
        self.cfg[k] = v; self.save()
        if k == 'size': self.apply_size()
        if k == 'model': self.update_hint()

    def set_status(self, t, kind='info'):
        self.status.configure(text=t, fg={'err': ERR, 'ok': GOOD}.get(kind, MUTED))
    def set_chip(self, text, color): self.chip.configure(text='●  ' + text, fg=color)

    # ---------- start / stop
    def toggle(self):
        if self.busy: return
        if self.running: self.stop()
        else: self.start()

    def lock_controls(self, on):
        for c in self.combos: c.configure(state='disabled' if on else 'readonly')
        self.model_seg.lock(on)

    def start(self):
        source = LANGS[self.vars['source'].get()]; key = self.cfg['model']
        repo = resolve_model(key, source == 'en')
        if not is_downloaded(repo):
            from tkinter import messagebox
            mb = INFO.get(repo, {}).get('mb', 150)
            if not messagebox.askyesno('Model downloaden', f'Het model "{INFO.get(repo, {}).get("title", repo)}" (± {mb} MB) staat nog niet op je pc.\n\n'
                                       'Het wordt nu eenmalig gedownload en daarna bewaard. Je hoeft het nooit opnieuw te downloaden.\n\nDoorgaan?'):
                return
        self.running = True; self.busy = True
        self.btn.configure(text='Stop ondertitels', bg=ERR, activebackground='#dc2626'); self.lock_controls(True)
        self.set_chip('Laden…', WARN); self.set_status('Model voorbereiden…')
        self.target = TARGETS[self.vars['target'].get()]
        threading.Thread(target=self._boot, args=(source, repo), daemon=True).start()

    def _boot(self, source, repo):
        try:
            t0 = time.time()
            if not is_downloaded(repo):
                self.q.put(('status', 'Model downloaden… 0%', 'info'))
                ensure_model(repo, lambda f: self.q.put(('status', f'Model downloaden… {int(f * 100)}%', 'info')))
            if not self.running: return
            self.q.put(('status', 'Model laden…', 'info'))
            model, device = load_model(repo)
            if not self.running: return
            self.device = device
            self.q.put(('status', 'Opwarmen…', 'info'))
            list(model.transcribe(np.zeros(SR, np.float32), beam_size=1, word_timestamps=True)[0])
            trim_memory()                      # laadpiek teruggeven aan Windows
            self.rec = Recognizer(model, device, source, self.q.put); self.rec.start()
            if self.target != 'none': self.tr = Translator(self.target, self.q.put); self.tr.start()
            self.loop = Loopback(self.rec.feed); self.loop.start()
            self.q.put(('live', f'Luistert naar je pc-geluid ({device}, klaar in {time.time() - t0:.0f} s)'))
        except Exception as e:
            log(traceback.format_exc()); self.q.put(('status', f'Fout: {e}', 'err')); self.q.put(('stopped',))

    def stop(self):
        self.running = False; self.busy = False
        if self.loop: self.loop.stop(); self.loop = None
        rec, self.rec = self.rec, None
        if rec: rec.running = False; threading.Thread(target=self._release, args=(rec,), daemon=True).start()
        if self.tr: self.tr.running = False; self.tr.ev.set(); self.tr = None
        self.btn.configure(text='Start ondertitels', bg=ACC, activebackground=ACC_D); self.lock_controls(False)
        self.clear_caption(); self.meter.coords(self.bar, 0, 0, 0, 6)
        if self.cfg['wipe_on_stop']: self.clear_hist()
        self.set_chip('Gestopt', MUTED); self.set_status('Gestopt.'); self.stats.configure(text='')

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
                    if m[2] == 'err': self.set_chip('Fout', ERR)
                elif kind == 'live': self.busy = False; self.set_chip('Live', GOOD); self.set_status(m[1], 'ok')
                elif kind == 'stopped': self.stop()
                elif kind == 'words' and self.running: self.on_words(*m[1:])
                elif kind == 'translated' and self.running and self.target != 'none': self.render(m[1], '')
                elif kind == 'storage': self.apply_storage(*m[1:])
                elif kind == 'dlprogress': self.rows[m[1]]['pb']['value'] = m[2] * 100; self.rows[m[1]]['status'].configure(text=f'Downloaden… {int(m[2] * 100)}%')
                elif kind == 'dldone':
                    self.dl_threads.discard(m[1])
                    if m[2]: self.rows[m[1]]['status'].configure(text='Downloaden mislukt: ' + m[2][:60], fg=ERR)
                    threading.Thread(target=self.refresh_storage, daemon=True).start()
        except queue.Empty: pass
        self.tick += 1
        if self.tick % 16 == 0:                          # ongeveer elke seconde
            self.prune_hist()
            if self.tab == 'transcript': self.render_hist()
            if self.tab == 'storage': self.sum_ram.configure(text=f'Geheugen (RAM) nu: {ram_mb():.0f} MB')
        if self.rec:
            w = self.meter.winfo_width(); lvl = min(1.0, (self.rec.level ** 0.5) * 1.6)
            self.meter.coords(self.bar, 0, 0, int(w * lvl), 6)
        self.root.after(60, self.poll)

    def close(self):
        self.stop(); self.hist = []; self.sent = []; self.save(); self.root.destroy()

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
