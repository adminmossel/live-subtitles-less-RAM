"""Tests voor de logica zonder scherm of audio-apparaten. Uitvoeren: python -m unittest discover -s tests -v"""
import os, sys, time, tempfile, json, unittest
from pathlib import Path
os.environ['APPDATA'] = tempfile.mkdtemp(); os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import audio_select, cleanup, hotkeys, insights, quality, speakers, i18n

SR = 16000
def voice(f0, secs=2.0, formant=1.0):
    x = np.arange(int(SR * secs)) / SR
    return (sum(np.sin(2 * np.pi * f0 * k * x) / k ** formant for k in range(1, 14)) * 0.05).astype(np.float32)
def E(text, spk=None, mark=False, wall=None): return dict(text=text, spk=spk, mark=mark, wall=wall or time.time(), tr=None, lang='en')


class Speakers(unittest.TestCase):
    def test_two_voices_separated(self):
        d = speakers.Diarizer(3)
        seq = [d.assign(voice(110)), d.assign(voice(110)), d.assign(voice(240)), d.assign(voice(240)), d.assign(voice(110))]
        self.assertEqual(seq[0], seq[1]); self.assertEqual(seq[2], seq[3]); self.assertNotEqual(seq[1], seq[2]); self.assertEqual(seq[4], seq[0])
        self.assertEqual(d.count, 2)
    def test_same_voice_stays_one_speaker(self):
        d = speakers.Diarizer(3)
        for f in (118, 122, 120, 116, 124): d.assign(voice(f))
        self.assertEqual(d.count, 1)
    def test_silence_and_noise_do_not_create_speakers(self):
        d = speakers.Diarizer(3)
        self.assertIsNone(d.assign(np.zeros(SR * 2, np.float32)))
        self.assertIsNone(d.assign((np.random.RandomState(1).randn(SR * 2) * 0.0005).astype(np.float32)))
        self.assertEqual(d.count, 0)
    def test_max_speakers_respected(self):
        d = speakers.Diarizer(2)
        for f in (100, 100, 200, 200, 400, 400, 150, 150): d.assign(voice(f))
        self.assertLessEqual(d.count, 2)
    def test_pitch_octave_accuracy(self):
        for f in (100, 150, 220, 300):
            p = speakers._pitch(voice(f)); self.assertIsNotNone(p); self.assertAlmostEqual(p / f, 1.0, delta=0.05)


class Insights(unittest.TestCase):
    def test_search_all_terms_case_insensitive(self):
        es = [E('Het BUDGET is klaar'), E('Morgen vergadering'), E('Budget en vergadering')]
        self.assertEqual(len(insights.search(es, 'budget')), 2)
        self.assertEqual(len(insights.search(es, 'budget vergadering')), 1)
        self.assertEqual(len(insights.search(es, '')), 3)
    def test_action_items_dutch_and_english(self):
        es = [E('We moeten de offerte vrijdag versturen'), E('Het weer is mooi vandaag'), E('Can you send me the file please'), E("I'll call the client tomorrow"), E('ok')]
        got = [e['text'] for e in insights.action_items(es)]
        self.assertEqual(len(got), 3); self.assertNotIn('Het weer is mooi vandaag', got)
    def test_summary_includes_marked_and_keeps_order(self):
        es = [E(f'Dit is zin nummer {i} over de planning van het project') for i in range(10)]
        es[7]['mark'] = True; es[7]['text'] = 'Dit is een heel andere maar gemarkeerde zin hier'
        out = insights.summarize(es, 5)
        self.assertIn(es[7], out); self.assertEqual(out, sorted(out, key=es.index)); self.assertLessEqual(len(out), 5)
    def test_summary_text_has_sections(self):
        labels = {k: k for k in ('summary', 'actions', 'marked', 'none', 'topics', 'duration')}; labels['title'] = 'T {date}'; labels['duration'] = '{n}/{m}'
        txt = insights.build_summary_text([E('We moeten dit snel regelen vandaag nog', 0)] * 3, labels)
        self.assertIn('SUMMARY', txt); self.assertIn('ACTIONS', txt); self.assertIn('Spreker 1', txt)
        self.assertEqual(insights.build_summary_text([], labels), 'none\n')


class Hotkeys(unittest.TestCase):
    def test_parse_and_normalize(self):
        self.assertEqual(hotkeys.parse('Ctrl+Alt+S'), (0x3, ord('S')))
        self.assertEqual(hotkeys.normalize('ctrl + shift + f5'), 'Ctrl+Shift+F5')
        self.assertEqual(hotkeys.normalize('alt+space'), 'Alt+Space')
    def test_invalid(self):
        for bad in ('S', 'Ctrl', 'Ctrl+', 'Ctrl+Alt', 'Ctrl+AB', 'Ctrl+S+D', '', 'Ctrl+F13'):
            with self.assertRaises(ValueError, msg=bad): hotkeys.parse(bad)
    def test_defaults_valid_and_unique(self):
        parsed = [hotkeys.parse(v) for v in hotkeys.DEFAULTS.values()]; self.assertEqual(len(set(parsed)), len(parsed))
    def test_manager_reports_unsupported_off_windows(self):
        if os.name == 'nt': self.skipTest('alleen buiten Windows')
        r = hotkeys.HotkeyManager(lambda a: None).start({'toggle': 'Ctrl+Alt+S', 'bad': 'x'})
        self.assertEqual(r, {'toggle': 'unsupported', 'bad': 'invalid'})


class AutoSelector(unittest.TestCase):
    def setUp(self):
        self.t = [0.0]; self.out = []; self.sw = []
        self.s = audio_select.AutoSelector(lambda a: self.out.append(float(a[0])), 'system', on_switch=self.sw.append, clock=lambda: self.t[0])
    def loud(self, v=0.1): return np.full(800, v, np.float32)
    def quiet(self): return np.zeros(800, np.float32)
    def feed_for(self, kind, arr, secs, step=0.1):
        for _ in range(int(secs / step)): self.t[0] += step; self.s.feed(kind, arr)
    def test_starts_on_system_like_the_old_version(self):
        self.assertEqual(self.s.active, 'system')
    def test_mic_only_after_long_system_silence_and_loud_mic(self):
        self.feed_for('mic', self.loud(0.05), 3); self.assertEqual(self.s.active, 'system')          # nog geen 5 s stilte
        self.feed_for('mic', self.loud(0.05), 4); self.assertEqual(self.s.active, 'mic'); self.assertEqual(self.sw, ['mic'])
    def test_room_noise_never_switches(self):
        self.feed_for('mic', self.loud(0.01), 30); self.assertEqual(self.s.active, 'system')
    def test_system_sound_wins_immediately_even_with_noisy_mic(self):
        self.feed_for('mic', self.loud(0.05), 8); self.assertEqual(self.s.active, 'mic')
        for _ in range(5): self.t[0] += 0.1; self.s.feed('system', self.loud(0.1)); self.s.feed('mic', self.loud(0.05))
        self.assertEqual(self.s.active, 'system')
    def test_inactive_audio_not_forwarded(self):
        self.s.feed('system', self.loud(0.1)); self.out.clear(); self.s.feed('mic', self.loud(0.05)); self.assertEqual(self.out, [])


class Quality(unittest.TestCase):
    def test_music_and_credit_hallucinations_blocked(self):
        for bad in ('Muziek', '♪', '♪ Muziek ♪', '[Muziek]', '(music)', 'Applaus.', 'Music', '*applause*', 'Ondertitels door de Amara.org gemeenschap',
                    'Ondertiteling door Stichting', 'Thanks for watching!', 'Bedankt voor het kijken.', 'Subtitles by the Amara.org community', '♪♪', '...'):
            self.assertTrue(quality.is_hallucination(bad), bad)
    def test_real_speech_is_kept(self):
        for good in ('De muziek was gisteren erg hard.', 'Ik hou van muziek maken', 'We hebben ondertitels nodig voor de video.', 'Hallo allemaal.',
                     'Can you play some music please', 'Dank je wel voor je hulp bij het project'):
            self.assertFalse(quality.is_hallucination(good), good)
    def test_loops(self):
        self.assertTrue(quality.is_loop('ja ja ja ja ja ja ja')); self.assertTrue(quality.is_loop('dat is goed dat is goed dat is goed dat is goed'))
        self.assertFalse(quality.is_loop('dat is goed want dat is ook zo en nee dat klopt niet'))
    def test_segment_and_word_filters(self):
        S = lambda nsp, lp, cr=1.0: type('S', (), dict(no_speech_prob=nsp, avg_logprob=lp, compression_ratio=cr))()
        self.assertTrue(quality.segment_ok(S(0.05, -0.3))); self.assertFalse(quality.segment_ok(S(0.7, -0.9)))
        self.assertFalse(quality.segment_ok(S(0.1, -1.5))); self.assertFalse(quality.segment_ok(S(0.1, -0.3, 3.0)))
        w = [(0, 1, ' Hallo'), (1, 2, ' daar'), (2, 3, ' blub')]
        self.assertEqual(quality.filter_words(w, [0.9, 0.8, 0.05])[0], w[:2])
        self.assertEqual(quality.filter_words([(0, 1, ' Muziek')], [0.9])[0], [])
    def test_gain_boosts_quiet_never_attenuates(self):
        q = (np.sin(np.arange(16000) / 5) * 0.02).astype(np.float32); out = quality.normalize_gain(q)
        self.assertGreater(float(np.abs(out).max()), 0.1); self.assertLessEqual(float(np.abs(out).max()), 1.0)
        loud = (np.sin(np.arange(16000) / 5) * 0.8).astype(np.float32); self.assertTrue(np.array_equal(quality.normalize_gain(loud), loud))
        silence = np.zeros(1000, np.float32); self.assertTrue(np.array_equal(quality.normalize_gain(silence), silence))


class Doubt(unittest.TestCase):
    def test_script_filter(self):
        self.assertFalse(quality.script_ok('这是一个测试 句子 hello', 'nl')); self.assertFalse(quality.script_ok('Привет как дела', 'en'))
        self.assertTrue(quality.script_ok('Dit is een zin met é en ï', 'nl')); self.assertTrue(quality.script_ok('Merhaba nasılsın ğş', 'tr'))
        self.assertTrue(quality.script_ok('これはテスト', 'ja')); self.assertTrue(quality.script_ok('anything', None))
    def test_doubtful_and_stable_prefix(self):
        self.assertFalse(quality.doubtful([0.9, 0.95, 0.8, 0.9])); self.assertTrue(quality.doubtful([0.5, 0.4, 0.6, 0.55])); self.assertFalse(quality.doubtful([0.1]))
        buf = [(1.0, 1.2, 'a'), (1.2, 1.4, 'b'), (1.4, 1.6, 'c')]
        self.assertEqual(quality.stable_prefix(buf, {1.0: 0.9, 1.2: 0.3, 1.4: 0.99}), buf[:1])         # stopt bij het eerste onzekere woord
        self.assertEqual(quality.stable_prefix(buf, {}), buf)


class Cleanup(unittest.TestCase):
    def test_tidy(self):
        self.assertEqual(cleanup.tidy('hallo allemaal , dit is de de test .  we gaan beginnen'), 'Hallo allemaal, dit is de test. We gaan beginnen')
        self.assertEqual(cleanup.tidy('ik denk uh dat het uhm goed is'), 'Ik denk dat het goed is')
        self.assertEqual(cleanup.tidy('nee nee dat klopt niet'), 'Nee nee dat klopt niet')                  # bewuste herhaling blijft
        self.assertEqual(cleanup.tidy('Ja.'), 'Ja.'); self.assertEqual(cleanup.tidy(''), '')
    def test_tidy_is_fast(self):
        s = 'dit is een lange zin met uh veel woorden de de erin ' * 6; t0 = time.perf_counter()
        for _ in range(1000): cleanup.tidy(s)
        self.assertLess((time.perf_counter() - t0) / 1000, 0.001)                                             # minder dan 1 ms per zin


class Manifest(unittest.TestCase):
    """MakeAppx is streng op de volgorde in <Capabilities>: DeviceCapability moet na de andere capabilities komen."""
    def test_capabilities_order_and_identity_untouched(self):
        import re
        s = (Path(__file__).resolve().parent.parent / 'packaging' / 'msix' / 'AppxManifest.xml.template').read_text('utf-8')
        body = re.search(r'<Capabilities>(.*?)</Capabilities>', s, re.S).group(1)
        names = re.findall(r'<(\w+:)?(Capability|DeviceCapability)\b', body)
        kinds = [(p or '') + n for p, n in names]
        self.assertEqual(kinds, ['Capability', 'rescap:Capability', 'DeviceCapability'])
        self.assertIn('Name="__PACKAGE_NAME__"', s); self.assertIn('Publisher="__PUBLISHER__"', s)
        import xml.dom.minidom as m; m.parseString(s.replace('__', 'x'))


class Assets(unittest.TestCase):
    """De logo-formaten voor de MSIX en de Store moeten bestaan, de juiste afmetingen hebben en het ontwerp niet wijzigen."""
    ROOT = Path(__file__).resolve().parent.parent
    def setUp(self):
        try: import PIL  # noqa
        except ImportError: self.skipTest('Pillow niet geïnstalleerd')
    def test_manifest_assets_exist_with_exact_sizes(self):
        from PIL import Image
        A = self.ROOT / 'packaging' / 'msix' / 'Assets'
        for name, n in (('StoreLogo.png', 50), ('Square150x150Logo.png', 150), ('Square44x44Logo.png', 44), ('Square44x44Logo.scale-200.png', 88),
                        ('Square44x44Logo.targetsize-32_altform-unplated.png', 32), ('Square150x150Logo.scale-400.png', 600)):
            im = Image.open(A / name); self.assertEqual(im.size, (n, n), name); self.assertEqual(im.mode, 'RGBA', name)
        self.assertEqual(Image.open(self.ROOT / 'store-assets' / 'StoreIcon-300x300.png').size, (300, 300))
    def test_downscale_keeps_design_and_transparency(self):
        from PIL import Image
        src = Image.open(self.ROOT / 'icon.png').convert('RGBA'); small = Image.open(self.ROOT / 'packaging' / 'msix' / 'Assets' / 'Square150x150Logo.png').convert('RGBA')
        ref = src.resize((150, 150), Image.LANCZOS); self.assertEqual(small.getpixel((0, 0))[3], 0)               # transparante hoek blijft transparant
        diff = sum(abs(a - b) for pa, pb in zip(small.getdata(), ref.getdata()) for a, b in zip(pa[:3], pb[:3]) if pa[3] > 250) / max(1, sum(1 for p in small.getdata() if p[3] > 250))
        self.assertLess(diff, 12)                                                                                    # gemiddeld nauwelijks verschil met een gewone verkleining
    def test_ico_has_all_sizes(self):
        from PIL import Image
        self.assertTrue({(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (256, 256)} <= set(Image.open(self.ROOT / 'icon.ico').info['sizes']))


class I18n(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        import string
        self.assertEqual(set(i18n.NL), set(i18n.EN)); f = string.Formatter()
        for k in i18n.NL:
            self.assertEqual({x[1] for x in f.parse(i18n.NL[k]) if x[1]}, {x[1] for x in f.parse(i18n.EN[k]) if x[1]}, k)
    def test_all_keys_used_by_app_exist(self):
        import re
        src = (Path(__file__).resolve().parent.parent / 'app.py').read_text('utf-8')
        for k in set(re.findall(r"\bt\(['\"]([A-Za-z0-9_.]+)['\"]", src)):
            if k.endswith(('.', '_')): continue
            self.assertIn(k, i18n.NL, k); self.assertIn(k, i18n.EN, k)
    def test_switching_language(self):
        i18n.set_lang('en'); self.assertEqual(i18n.t('spk.fmt', n=2), 'Speaker 2'); self.assertEqual(i18n.lang_name('nl'), 'Dutch')
        i18n.set_lang('nl'); self.assertEqual(i18n.t('spk.fmt', n=2), 'Spreker 2'); self.assertEqual(i18n.lang_name('nl'), 'Nederlands')


class AppCore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app; cls.app = app
    def test_old_config_is_migrated(self):
        p = Path(tempfile.mkdtemp()) / 'c.json'
        p.write_text(json.dumps({'source': 'Nederlands', 'target': 'Engels', 'model': 'small', 'size': 'Groot', 'keep': 10, 'cx': 100, 'by': 900, 'wipe_on_stop': True}))
        c = self.app.load_cfg(p)
        self.assertEqual((c['src_lang'], c['tgt_lang'], c['model'], c['keep'], c['cx'], c['by'], c['wipe_on_stop']), ('nl', 'en', 'small', 10, 100, 900, True))
        self.assertEqual(c['font_size'], int(38 * 0.7)); self.assertIsNone(c['ui_lang'])          # eerste keer: taal nog kiezen
    def test_broken_config_falls_back_to_defaults(self):
        p = Path(tempfile.mkdtemp()) / 'c.json'; p.write_text('{kapot')
        self.assertEqual(self.app.load_cfg(p)['model'], 'base')
        p.write_text(json.dumps({'opacity': 9, 'font_size': 'x', 'fg': 'rood', 'hotkeys': {'toggle': 5}, 'keep': 77}))
        c = self.app.load_cfg(p); self.assertEqual((c['opacity'], c['fg'], c['keep']), (1.0, '#ffffff', 3)); self.assertEqual(c['hotkeys']['toggle'], 'Ctrl+Alt+S')
    def test_export_keeps_old_format_and_adds_speakers(self):
        es = [dict(t0=1.0, t1=2.0, wall=1e9, text='Hallo', tr=None), dict(t0=3.0, t1=4.0, wall=1e9 + 3, text='Hoi', tr='Hi', spk=1, mark=True)]
        txt = self.app.build_txt(es); self.assertIn('Hallo', txt); self.assertIn('★ Spreker 2: Hoi', txt); self.assertIn('↳ Hi', txt)
        self.assertEqual(self.app.build_txt(es, only_marked=True).count('Hallo'), 0)
        srt = self.app.build_srt(es); self.assertIn('00:00:00,000 -->', srt); self.assertIn('Spreker 2: Hoi', srt)
    def test_audio_default_is_system_and_old_auto_is_reset(self):
        p = Path(tempfile.mkdtemp()) / 'c.json'
        p.write_text(json.dumps({'audio_mode': 'auto', 'audio_last': 'mic'}))                  # zoals de testversie 1.1 het bewaarde
        c = self.app.load_cfg(p); self.assertEqual((c['audio_mode'], c['audio_last']), ('system', 'system'))
        p.write_text(json.dumps({'audio_mode': 'mic', 'cfg_ver': 2})); self.assertEqual(self.app.load_cfg(p)['audio_mode'], 'mic')   # een bewuste keuze blijft
    def test_accuracy_and_vocab_sanitized(self):
        c = self.app.sanitize(dict(self.app.DEFAULTS, accuracy='turbo', vocab='  Tygo,  Massalt;; Meppel  ' + 'x' * 300))
        self.assertEqual(c['accuracy'], 'fast'); self.assertTrue(c['vocab'].startswith('Tygo Massalt Meppel ')); self.assertLessEqual(len(c['vocab']), 200)
    def test_store_link_matches_docs(self):
        doc = (Path(__file__).resolve().parent.parent / 'docs' / 'MICROSOFT_STORE.md').read_text('utf-8')
        self.assertIn(self.app.STORE_URL.rsplit('/', 1)[1], doc)
    def test_ram_profiles(self):
        R = self.app.RAM_MODES; self.assertGreater(R['normal']['max_buf'], R['eco']['max_buf']); self.assertGreater(R['eco']['max_buf'], R['max']['max_buf'])
        self.assertEqual((R['normal']['idle'], R['eco']['idle']), (0, 0)); self.assertGreater(R['max']['idle'], 0)


class RecognizerFlow(unittest.TestCase):
    """Pauze, model-uit-bij-stilte en terugladen, met een nepmodel (geen echt model nodig)."""
    def make(self, profile=None, loader=None):
        import app
        class W: 
            def __init__(s, a, b, w): s.start, s.end, s.word, s.probability = a, b, w, 1.0
        class Seg:
            def __init__(s): s.no_speech_prob = 0.0; s.avg_logprob = -0.1; s.words = [W(0.0, 0.4, ' hello'), W(0.4, 0.8, ' world.')]
        class Info: all_language_probs = [('en', 0.99)]
        class Model:
            def transcribe(s, audio, **kw): return iter([Seg()]), Info()
        self.msgs = []
        return app.Recognizer(Model(), 'CPU', 'en', self.msgs.append, profile=profile, loader=loader)
    def test_paused_ignores_audio(self):
        r = self.make(); r.paused = True; r.feed(voice(150, 0.5)); self.assertEqual(r.total, 0)
        r.paused = False; r.feed(voice(150, 0.5)); self.assertGreater(r.total, 0)
    def test_unload_and_reload(self):
        import app
        loads = []
        prof = dict(app.RAM_MODES['max'], idle=1)
        cls = None
        def loader(): loads.append(1); return cls(), 'CPU'
        r = self.make(prof, loader); cls = r.model.__class__
        r.feed(voice(150, 1.0)); r.feed(np.zeros(SR * 2, np.float32))
        r.start(); t0 = time.time()
        while r.model is not None and time.time() - t0 < 6: time.sleep(0.1)
        self.assertIsNone(r.model, 'model niet uit geheugen gehaald')
        r.feed(voice(150, 1.5)); t0 = time.time()
        while not loads and time.time() - t0 < 8: time.sleep(0.1)
        r.running = False
        self.assertTrue(loads, 'model niet teruggeladen bij spraak')
    def test_auto_language_decides_quickly(self):
        import app
        class W:
            def __init__(s, a, b, w): s.start, s.end, s.word, s.probability = a, b, w, 0.9
        class Seg:
            def __init__(s): s.no_speech_prob = 0.02; s.avg_logprob = -0.2; s.compression_ratio = 1.2; s.words = [W(0, .4, ' dit'), W(.4, .8, ' is'), W(.8, 1.2, ' een'), W(1.2, 1.6, ' test.')]
        class Info: all_language_probs = [('nl', 0.93), ('en', 0.04), ('de', 0.01)]
        class Model:
            def transcribe(s, audio, **kw): return iter([Seg()]), Info()
        msgs = []; r = app.Recognizer(Model(), 'CPU', 'auto', msgs.append)
        r.feed(voice(150, 1.5)); r._pass()
        self.assertEqual(r.lang, 'nl', 'taal niet meteen vastgezet bij 93% zekerheid')
        self.assertTrue(msgs and msgs[-1][0] == 'words' and msgs[-1][1] is not None)
    def test_auto_language_waits_when_unsure(self):
        import app
        class W:
            def __init__(s, a, b, w): s.start, s.end, s.word, s.probability = a, b, w, 0.9
        class Seg:
            def __init__(s): s.no_speech_prob = 0.02; s.avg_logprob = -0.2; s.compression_ratio = 1.2; s.words = [W(0, .4, ' dit'), W(.4, .8, ' is'), W(.8, 1.2, ' test')]
        class Info: all_language_probs = [('nl', 0.6), ('en', 0.4)]
        class Model:
            def transcribe(s, audio, **kw): return iter([Seg()]), Info()
        r = app.Recognizer(Model(), 'CPU', 'auto', [].append); r.feed(voice(150, 1.5)); r._pass()
        self.assertIsNone(r.lang); r._pass(); self.assertEqual(r.lang, 'nl')                                  # twijfel: pas na twee gelijke rondes
    def test_beam_and_hotwords_are_passed_and_old_versions_tolerated(self):
        import app
        calls = []
        class Info: all_language_probs = [('en', 0.99)]
        class Model:
            def transcribe(s, audio, **kw): calls.append(kw); return iter([]), Info()
        r = app.Recognizer(Model(), 'CPU', 'en', [].append, beam=5, vocab='Tygo Massalt')
        r._transcribe(voice(150, 1.0), '', 1.0)
        self.assertEqual((calls[-1]['beam_size'], calls[-1]['hotwords']), (5, 'Tygo Massalt'))
        class Old:
            def transcribe(s, audio, **kw):
                if 'hotwords' in kw: raise TypeError('unexpected keyword hotwords')
                calls.append(kw); return iter([]), Info()
        r = app.Recognizer(Old(), 'CPU', 'en', [].append, vocab='x'); r._transcribe(voice(150, 1.0), '', 1.0)
        self.assertNotIn('hotwords', calls[-1])
        self.assertEqual(app.Recognizer(Model(), 'GPU', 'en', [].append, beam=1).beam, 3)
    def _fake(self, calls, results):
        class W:
            def __init__(s, a, b, w, p): s.start, s.end, s.word, s.probability = a, b, w, p
        class Seg:
            def __init__(s, ws): s.no_speech_prob = 0.02; s.avg_logprob = -0.3; s.compression_ratio = 1.2; s.words = [W(i * .3, i * .3 + .25, w, p) for i, (w, p) in enumerate(ws)]
        class Info: all_language_probs = [('nl', 0.99)]
        class M:
            def transcribe(s, audio, **kw): calls.append(kw['beam_size']); return iter([Seg(results[min(len(calls) - 1, len(results) - 1)])]), Info()
        return M()
    def test_recheck_only_when_doubtful_and_fast_and_picks_better(self):
        import app
        weak = [(' ik', .5), (' eet', .4), (' appel', .5), (' vandaag', .45)]; good = [(' ik', .9), (' eet', .9), (' een', .85), (' appel', .9)]
        calls = []; r = app.Recognizer(self._fake(calls, [weak, good]), 'CPU', 'nl', [].append); r.last_ms = 300
        words, decided, probs = r._transcribe(voice(150, 1.0), '', 1.0)
        self.assertEqual(calls, [1, 5]); self.assertEqual([w[2].strip() for w in words], ['ik', 'eet', 'een', 'appel']); self.assertEqual(r.rechecks, 1)
        calls2 = []; r = app.Recognizer(self._fake(calls2, [weak, good]), 'CPU', 'nl', [].append); r.last_ms = 1500      # pc te traag: geen nacheck
        r._transcribe(voice(150, 1.0), '', 1.0); self.assertEqual(calls2, [1])
        calls3 = []; r = app.Recognizer(self._fake(calls3, [good]), 'CPU', 'nl', [].append); r.last_ms = 300               # zeker: geen nacheck
        r._transcribe(voice(150, 1.0), '', 1.0); self.assertEqual(calls3, [1])
        calls4 = []; r = app.Recognizer(self._fake(calls4, [weak, good]), 'CPU', 'nl', [].append, recheck=False); r.last_ms = 300
        r._transcribe(voice(150, 1.0), '', 1.0); self.assertEqual(calls4, [1])
    def test_wrong_script_is_dropped_when_language_known(self):
        import app
        zh = [(' 这是', .9), (' 一个', .9), (' 测试', .9)]
        r = app.Recognizer(self._fake([], [zh]), 'CPU', 'nl', [].append); self.assertEqual(r._transcribe(voice(150, 1.0), '', 1.0)[0], [])
    def test_unsure_tentative_words_are_hidden_until_confirmed(self):
        import app
        msgs = []; seq = [[(' dit', .9), (' is', .9), (' een', .3), (' test', .9)]] * 2
        calls = []; r = app.Recognizer(self._fake(calls, seq), 'CPU', 'nl', msgs.append, recheck=False); r.feed(voice(150, 1.5)); r._pass()
        self.assertEqual(msgs[-1][2], 'dit is')                                   # ' een' is onzeker: dat en alles erna wacht op bevestiging
        r._pass(); self.assertEqual([w[2] for w in msgs[-1][1]], ['dit', 'is', 'een', 'test'][:len(msgs[-1][1])])
    def test_emitted_words_carry_speaker_slot(self):
        r = self.make(); r._send([(0, .4, 'hi')], [], 10, 1.0, spk=1)
        self.assertEqual(self.msgs[-1][0], 'words'); self.assertEqual(self.msgs[-1][-1], 1)


if __name__ == '__main__': unittest.main()
