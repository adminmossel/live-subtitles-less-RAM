"""Maakt Store-screenshots (1920x1080, PNG) van de ECHTE app, met voorbeeldgegevens, in het Nederlands en Engels.

Gebruik (op Windows, in de projectmap):
    pip install pillow
    python tools/make_screenshots.py            # NL en EN
    python tools/make_screenshots.py --lang nl  # alleen Nederlands
Resultaat: store-screenshots/nl en store-screenshots/en (8 afbeeldingen per taal; de Store accepteert er maximaal 10).

Je eigen instellingen blijven onaangetast: het script gebruikt een tijdelijke instellingenmap en slaat niets op.
Het scherm moet minstens 1280x800 zijn en niet door andere vensters bedekt worden tijdens het maken (± 1 minuut)."""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 1920, 1080
BRAND, BRAND2 = (91, 75, 214), (140, 90, 240)

TEXT = {
    'nl': dict(
        sentences=[('Goedemorgen allemaal, welkom bij de bespreking.', 0), ('We moeten de offerte vrijdag nog versturen.', 1), ('Kun je de cijfers van vorige maand nog even controleren?', 0),
                   ('Ik neem het budget mee en stuur het voor woensdag door.', 1), ('Dan plannen we volgende week de afronding.', 0), ('Belangrijk: de deadline voor de klant is 15 maart.', 1)],
        trans={0: 'Good morning everyone, welcome to the meeting.'}, lang='nl',
        shots=[('01-live', 'Live ondertitels voor alles op je pc', 'Zie direct wat er wordt gezegd, in YouTube, vergaderingen en games'),
               ('02-zwevende-balk', 'Zwevende ondertitels boven elk programma', 'Pas lettertype, kleur, grootte en doorzichtigheid helemaal aan'),
               ('03-vertalen', 'Live vertalen in twee richtingen', 'Bijvoorbeeld Nederlands naar Engels, en weer terug'),
               ('04-uiterlijk', 'Maak de ondertitels precies zoals jij wilt', 'Ondertitelontwerper met direct voorbeeld'),
               ('05-transcript', 'Slim transcript', 'Zoek in het gesprek, markeer belangrijke zinnen en kopieer'),
               ('06-samenvatting', 'Automatische samenvatting en actiepunten', 'Lokaal gemaakt, zonder internet of AI-model'),
               ('07-instellingen', 'Sneltoetsen en zuinig met geheugen', 'Start, pauzeer en verberg met een toetsencombinatie'),
               ('08-privacy', 'Je gesprekken blijven op je pc', 'Geen account en geen opname: tekst staat alleen in het geheugen')],
        overlay=('Kun je de cijfers van vorige maand nog even controleren?', 'Spreker 2'), bullets=['Spraakherkenning draait lokaal op je pc', 'Geen account nodig', 'Er wordt geen geluid opgeslagen', 'Alleen vertalen gebruikt een beetje internet', 'Transcript alleen in het geheugen, tot jij opslaat']),
    'en': dict(
        sentences=[('Good morning everyone, welcome to the meeting.', 0), ('We need to send the quote by Friday.', 1), ('Can you double-check last month\'s numbers, please?', 0),
                   ('I will take the budget and send it over before Wednesday.', 1), ('Then we plan the wrap-up for next week.', 0), ('Important: the deadline for the client is March 15.', 1)],
        trans={0: 'Goedemorgen allemaal, welkom bij de bespreking.'}, lang='en',
        shots=[('01-live', 'Live subtitles for everything on your PC', 'See what is being said right away, in YouTube, meetings and games'),
               ('02-floating-bar', 'Floating subtitles above any program', 'Fully customize font, color, size and transparency'),
               ('03-translate', 'Live translation in both directions', 'For example Dutch to English, and back again'),
               ('04-appearance', 'Make the subtitles exactly how you want', 'Subtitle designer with instant preview'),
               ('05-transcript', 'Smart transcript', 'Search the conversation, mark key sentences and copy'),
               ('06-summary', 'Automatic summary and action items', 'Made locally, without internet or an AI model'),
               ('07-settings', 'Hotkeys and light on memory', 'Start, pause and hide with a key combination'),
               ('08-privacy', 'Your conversations stay on your PC', 'No account and no recording: text only lives in memory')],
        overlay=('Can you double-check last month\'s numbers, please?', 'Speaker 2'), bullets=['Speech recognition runs locally on your PC', 'No account needed', 'No audio is stored', 'Only translation uses a little internet', 'Transcript only in memory, until you save']),
}


def fonts():
    from PIL import ImageFont
    cands_b = ['C:/Windows/Fonts/segoeuib.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']
    cands_r = ['C:/Windows/Fonts/segoeui.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']
    def pick(c, size):
        for p in c:
            if os.path.exists(p): return ImageFont.truetype(p, size)
        return ImageFont.load_default()
    return (lambda s: pick(cands_b, s)), (lambda s: pick(cands_r, s))


def background():
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / H; d.line([(0, y), (W, y)], fill=tuple(int(BRAND[i] * (1 - k) * 0.55 + (24, 20, 48)[i] * k + 10) for i in range(3)))
    return im


def frame(win, title, sub, fb, fr, size_h=800):
    """Zet een screenshot van het appvenster, met schaduw en kop, op een 1920x1080 achtergrond."""
    from PIL import Image, ImageDraw, ImageFilter
    im = background(); d = ImageDraw.Draw(im)
    d.text((W // 2, 70), title, font=fb(58), fill='white', anchor='mt'); d.text((W // 2, 150), sub, font=fr(28), fill=(225, 220, 250), anchor='mt')
    k = size_h / win.height; w2 = win.resize((int(win.width * k), size_h), Image.LANCZOS)
    x, y = (W - w2.width) // 2, 215
    sh = Image.new('RGBA', (w2.width + 120, w2.height + 120), (0, 0, 0, 0)); ImageDraw.Draw(sh).rectangle([60, 70, 60 + w2.width, 70 + w2.height], fill=(0, 0, 0, 150))
    im.paste(sh.filter(ImageFilter.GaussianBlur(24)), (x - 60, y - 60), sh.filter(ImageFilter.GaussianBlur(24)))
    im.paste(w2, (x, y)); return im


def fake_video(fb, fr):
    from PIL import ImageDraw
    im = background(); d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / H; d.line([(0, y), (W, y)], fill=(int(30 + 120 * k), int(60 + 70 * k), int(120 + 40 * (1 - k))))
    d.ellipse([1300, 150, 1500, 350], fill=(255, 214, 120))
    d.polygon([(0, 760), (420, 430), (760, 700), (1100, 380), (1500, 720), (1920, 470), (1920, 1080), (0, 1080)], fill=(28, 44, 70))
    d.polygon([(0, 900), (500, 640), (900, 880), (1400, 600), (1920, 860), (1920, 1080), (0, 1080)], fill=(16, 26, 44))
    d.rectangle([0, 1000, W, H], fill=(10, 12, 20)); d.rectangle([60, 1030, W - 60, 1036], fill=(80, 84, 100)); d.rectangle([60, 1030, 1100, 1036], fill=(230, 60, 60))
    d.ellipse([1090, 1022, 1112, 1044], fill=(230, 60, 60)); d.text((60, 1055), '12:04 / 21:30', font=fr(22), fill=(210, 210, 220))
    return im


def build(lang, outdir):
    os.environ['APPDATA'] = tempfile.mkdtemp(); os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()      # eigen instellingen blijven onaangetast
    sys.path.insert(0, str(ROOT))
    if os.name == 'nt':
        try:
            import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception: pass
    import tkinter as tk
    from PIL import ImageGrab
    import app, i18n
    T = TEXT[lang]; fb, fr = fonts()
    app.ask_language = lambda r, d: lang
    root = tk.Tk(); a = app.App(root); root.geometry('1180x800+20+20'); root.lift(); root.attributes('-topmost', True)
    def pump(n=8):
        for _ in range(n): root.update(); time.sleep(0.12)
    def grab():
        pump(); x, y, w, h = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
        return ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert('RGB')
    outdir.mkdir(parents=True, exist_ok=True); t = i18n.t; shots = {k: (ti, su) for k, ti, su in T['shots']}
    # voorbeeldgegevens (alleen in het geheugen)
    now = time.time(); a.cfg['speakers'] = True; a.cfg['keep'] = app.SESSION
    for n, (txt, spk) in enumerate(T['sentences']):
        a.hist.append(dict(id=n + 1, t0=n * 5.0, t1=n * 5.0 + 4, wall=now - (len(T['sentences']) - n) * 20, text=txt, tr=T['trans'].get(n), spk=spk, mark=n in (1, 5), lang=T['lang']))
    a.hist_ver += 1; a.keep_seg.set(app.SESSION); a.update_keep_hint()
    def live_look():
        a.running = True; a.hero.configure(text=t('hero.live')); a.btn.style('danger', t('btn.stop')); a.set_chip(t('chip.live'), app.GOOD)
        a.status.configure(text=t('status.live', device='CPU') + ' · ' + t('audio.k_system'), fg=app.GOOD); a.meter['value'] = 55
        a.stats.configure(text=f'CPU: {t("stats.recog")} 0.4 s · RAM 210 MB'); a._sync_buttons()
    def save(key, img):
        p = outdir / f'{key}.png'; img.save(p, 'PNG', optimize=True)
        try:
            import oxipng; p.write_bytes(oxipng.optimize_from_memory(p.read_bytes(), level=4))
        except Exception: pass
        print('  ', p.name)
    def tab(k, scroll=None):
        a.show_tab(k)
        if scroll is not None and k in ('live', 'look', 'settings'): a.pages[k].canvas.yview_moveto(scroll)
        pump()
    live_look()
    tab('live', 0.0); save('01-live' if lang == 'nl' else '01-live', frame(grab(), *shots['01-live'], fb, fr))
    # 02: echte zwevende balk boven een voorbeeldvideo
    a.cfg.update(opacity=1.0); a.apply_style(); a.cfg['cx'], a.cfg['by'] = root.winfo_screenwidth() // 2, 640
    a.hidden = False; a.paused = False; a._hold_ms = 60000
    txt, who = T['overlay']; a.cur_spk = 1; a.render(txt, '', 1); pump(); ov = a.ov
    ox, oy, ow, oh = ov.winfo_rootx(), ov.winfo_rooty(), ov.winfo_width(), ov.winfo_height()
    ovimg = ImageGrab.grab(bbox=(ox, oy, ox + ow, oy + oh)).convert('RGB'); a.clear_caption(); a.cfg.update(opacity=0.92); a.apply_style()
    from PIL import Image, ImageDraw
    vid = fake_video(fb, fr); k = 1.25; big = ovimg.resize((int(ow * k), int(oh * k)), Image.LANCZOS); mask = Image.new('L', big.size, int(255 * 0.92))
    vid.paste(big, ((W - big.width) // 2, 780 - big.height // 2), mask)
    d = ImageDraw.Draw(vid); d.rectangle([0, 0, W, 190], fill=(0, 0, 0)); vid.paste(Image.new('RGB', (W, 190), (14, 12, 30)), (0, 0))
    d.text((W // 2, 50), shots['02-zwevende-balk' if lang == 'nl' else '02-floating-bar'][0], font=fb(58), fill='white', anchor='mt'); d.text((W // 2, 130), shots['02-zwevende-balk' if lang == 'nl' else '02-floating-bar'][1], font=fr(28), fill=(225, 220, 250), anchor='mt')
    save('02-zwevende-balk' if lang == 'nl' else '02-floating-bar', vid)
    # 03: twee richtingen
    a.running = False; a.cfg['two_way'] = True; a.cfg['tgt_lang'] = 'en' if lang == 'nl' else 'nl'; a.cfg['pair_a'] = 'nl' if lang == 'nl' else 'en'; a.var_two.set(True); a._lang_rows(); live_look()
    tab('live', 0.0); a.running = True; save('03-vertalen' if lang == 'nl' else '03-translate', frame(grab(), *shots['03-vertalen' if lang == 'nl' else '03-translate'], fb, fr))
    tab('look', 0.0); save('04-uiterlijk' if lang == 'nl' else '04-appearance', frame(grab(), *shots['04-uiterlijk' if lang == 'nl' else '04-appearance'], fb, fr))
    tab('transcript'); a.search_var.set(''); a.render_hist(force=True); save('05-transcript', frame(grab(), *shots['05-transcript'], fb, fr))
    a.running = False; tab('summary'); a.make_summary(); a.sum_info.configure(text=''); a.running = True; pump(); save('06-samenvatting' if lang == 'nl' else '06-summary', frame(grab(), *shots['06-samenvatting' if lang == 'nl' else '06-summary'], fb, fr))
    tab('settings', 0.12); save('07-instellingen' if lang == 'nl' else '07-settings', frame(grab(), *shots['07-instellingen' if lang == 'nl' else '07-settings'], fb, fr))
    # 08: privacy (kaart met het logo)
    im = background(); d = ImageDraw.Draw(im)
    try:
        logo = Image.open(ROOT / 'icon.png').convert('RGBA').resize((220, 220), Image.LANCZOS); im.paste(logo, ((W - 220) // 2, 130), logo)
    except Exception: pass
    d.text((W // 2, 400), shots['08-privacy'][0], font=fb(62), fill='white', anchor='mt'); d.text((W // 2, 490), shots['08-privacy'][1], font=fr(30), fill=(225, 220, 250), anchor='mt')
    for n, b in enumerate(T['bullets']): d.text((W // 2 - 420, 620 + n * 70), '✓  ' + b, font=fr(36), fill='white')
    save('08-privacy', im)
    root.destroy()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--lang', default='both', choices=['nl', 'en', 'both']); ap.add_argument('--out', default=str(ROOT / 'store-screenshots')); ap.add_argument('--_child', action='store_true')
    a = ap.parse_args(); langs = ['nl', 'en'] if a.lang == 'both' else [a.lang]
    if len(langs) == 2 and not a._child:                                # elke taal in een eigen proces (schone start)
        for lg in langs: subprocess.run([sys.executable, __file__, '--lang', lg, '--out', a.out, '--_child'], check=True)
        return
    print('Screenshots maken in', a.lang); build(langs[0], Path(a.out) / langs[0])


if __name__ == '__main__': main()
