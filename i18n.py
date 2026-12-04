"""Teksten van de app in het Nederlands en Engels. De taal kies je de eerste keer dat je de app opent
(en kun je later wijzigen bij Instellingen). t('sleutel', naam=waarde) geeft de tekst in de gekozen taal."""

LANG_CODES = ['nl', 'en', 'de', 'fr', 'es', 'it', 'pt', 'ja', 'ko', 'zh', 'ru', 'tr', 'ar', 'pl']

_lang = 'nl'


def set_lang(code):
    global _lang
    _lang = code if code in STR else 'nl'


def get_lang(): return _lang


def t(key, **kw):
    s = STR.get(_lang, {}).get(key)
    if s is None: s = STR['nl'].get(key, key)
    if kw:
        try: return s.format(**kw)
        except Exception: return s
    return s


def lang_names(lang=None):
    """{taalcode: naam} in de taal van de app."""
    n = NAMES.get(lang or _lang, NAMES['nl'])
    return {c: n[c] for c in LANG_CODES}


def lang_name(code): return NAMES.get(_lang, NAMES['nl']).get(code, code or '')


NAMES = {
    'nl': dict(nl='Nederlands', en='Engels', de='Duits', fr='Frans', es='Spaans', it='Italiaans', pt='Portugees', ja='Japans', ko='Koreaans',
               zh='Chinees', ru='Russisch', tr='Turks', ar='Arabisch', pl='Pools'),
    'en': dict(nl='Dutch', en='English', de='German', fr='French', es='Spanish', it='Italian', pt='Portuguese', ja='Japanese', ko='Korean',
               zh='Chinese', ru='Russian', tr='Turkish', ar='Arabic', pl='Polish'),
}

NL = {
    # navigatie en algemeen
    'nav.live': 'Live', 'nav.look': 'Uiterlijk', 'nav.transcript': 'Transcript', 'nav.summary': 'Samenvatting',
    'nav.storage': 'Opslag & modellen', 'nav.settings': 'Instellingen',
    'ver': 'Versie {v}', 'ver_oss': 'Versie {v} · open source (MIT)', 'licenses': 'Licenties en bronvermelding',
    'chip.stopped': 'Gestopt', 'chip.live': 'Live', 'chip.loading': 'Laden…', 'chip.error': 'Fout', 'chip.paused': 'Gepauzeerd',
    'hero.ready': 'Klaar om te starten', 'hero.loading': 'Bezig met opstarten…', 'hero.live': 'Ondertitels staan aan',
    'btn.start': 'Start ondertitels', 'btn.stop': 'Stop ondertitels', 'btn.pause': 'Pauzeer', 'btn.resume': 'Hervat',
    'btn.hide': 'Verberg ondertitels', 'btn.show': 'Toon ondertitels', 'btn.test': 'Toon test op scherm', 'btn.reset_pos': 'Reset positie',
    'btn.copy': 'Kopieer', 'btn.copy_marked': 'Kopieer gemarkeerd', 'btn.save_as': 'Opslaan als…', 'btn.clear_now': 'Wis nu',
    'btn.make_summary': 'Maak samenvatting nu', 'btn.keep_session': 'Bewaar het hele gesprek',
    'btn.download': 'Downloaden', 'btn.delete': 'Verwijderen', 'btn.busy': 'Bezig…', 'btn.cleanup': 'Opruimen',
    'btn.open_models': 'Open modellen-map', 'btn.open_prog': 'Open programma-map',
    # live
    'card.language': 'Taal', 'card.audio': 'Audiobron', 'card.quality': 'Kwaliteit', 'card.display': 'Weergave',
    'mode.one': 'Eén richting', 'mode.one_sub': 'Taal herkennen en eventueel vertalen',
    'mode.two': 'Twee richtingen', 'mode.two_sub': 'Automatisch heen en weer vertalen',
    'lang.auto': 'Automatisch', 'lang.off': 'Uit (geen vertaling)', 'lang.spoken': 'Gesproken taal', 'lang.translate_to': 'Vertalen naar',
    'lang.side_a': 'Taal A', 'lang.side_b': 'Taal B',
    'lang.two_desc': 'Wie Taal A spreekt, krijgt ondertitels in Taal B, en andersom. Een derde taal wordt naar Taal A vertaald. De taal wordt automatisch herkend, alleen tussen deze twee.',
    'lang.same_title': 'Kies twee verschillende talen', 'lang.same_desc': 'Taal A en Taal B zijn gelijk. Kies bij Twee richtingen twee verschillende talen.',
    'hint.lang_tip': 'Tip: kies je taal als je die weet. Dat is sneller en nauwkeuriger dan Automatisch. Met ⇄ wissel je de talen om.',
    'audio.desc': 'Waar komt het geluid vandaan? Bij Automatisch luistert de app naar allebei en gebruikt de bron waar geluid op zit. Je keuze wordt onthouden.',
    'audio.auto': 'Automatisch', 'audio.auto_sub': 'Kiest zelf', 'audio.system': 'Pc-geluid', 'audio.system_sub': 'Wat je pc afspeelt',
    'audio.mic': 'Microfoon', 'audio.mic_sub': 'Jouw stem / de kamer',
    'audio.k_system': 'pc-geluid', 'audio.k_mic': 'microfoon',
    'audio.remembered': 'Laatst gebruikt: {src}. De app begint daar de volgende keer mee.',
    'audio.active': 'Nu actief: {src}. Dit wordt onthouden voor de volgende keer.',
    'model.tiny': 'Snel', 'model.base': 'Gebalanceerd', 'model.small': 'Precies', 'model.turbo': 'Maximaal',
    'modelx.tiny.en': 'Engels - snel', 'modelx.base.en': 'Engels - gebalanceerd', 'modelx.small.en': 'Engels - precies',
    'modeld.tiny': 'Minste vertraging, iets meer fouten', 'modeld.base': 'Goede balans (aanbevolen)',
    'modeld.small': 'Nauwkeuriger, vraagt meer van je pc', 'modeld.turbo': 'Beste kwaliteit, erg zwaar voor je pc',
    'modeld.tiny.en': 'Alleen Engels, sneller voor Engels', 'modeld.base.en': 'Alleen Engels', 'modeld.small.en': 'Alleen Engels',
    'model.on_pc': '✓ op je pc', 'model.hint_have': 'Staat al op je pc, geen download nodig.',
    'model.hint_dl': 'Wordt bij de eerste keer gedownload (± {mb} MB) en daarna bewaard.',
    'model.in_use': 'Model in gebruik', 'model.in_use_desc': 'Stop eerst de ondertitels voordat je dit model verwijdert.',
    'model.delete_title': 'Model verwijderen', 'model.delete_ask': '"{name}" van je pc verwijderen? Je kunt het later opnieuw downloaden.',
    'size.Klein': 'Klein', 'size.Normaal': 'Normaal', 'size.Groot': 'Groot',
    'hint.drag': 'Sleep de ondertitels met je muis naar een andere plek.',
    'opt.speakers': 'Sprekers herkennen (experimenteel)', 'opt.speakers_desc': 'Toont Spreker 1, Spreker 2… voor de tekst. Werkt het best bij 2 tot 3 duidelijk verschillende stemmen.',
    'hint.hotkeys': 'Sneltoetsen: {toggle} start/stop · {pause} pauzeren · {hide} verbergen · {lock} vergrendelen (klikken gaan er dan doorheen).',
    # status
    'status.ready': 'Klaar om te starten.', 'status.stopped': 'Gestopt.', 'status.preparing': 'Model voorbereiden…',
    'status.downloading': 'Model downloaden… {p}%', 'status.loading': 'Model laden…', 'status.warming': 'Opwarmen…',
    'status.live': 'Luistert ({device})', 'status.ready_in': 'klaar in {s} s',
    'status.error': 'Fout: {e}', 'status.error_log': 'Fout bij herkennen (zie log.txt)',
    'status.slim_start': 'Eenmalig opruimen van overbodige onderdelen (ca. 170 MB)…', 'status.slim_done': 'Opgeruimd: ca. 170 MB vrijgemaakt.',
    'status.cleanup_tip': 'Tip: {n} aan overbodige bestanden kan weg (Opslag & modellen → Opruimen).',
    'status.model_sleeping': 'Stilte: model tijdelijk uit het geheugen gehaald om RAM te besparen.',
    'status.model_waking': 'Spraak gehoord: model wordt opnieuw geladen…',
    'status.summary_ready': 'Samenvatting is klaar (zie tabblad Samenvatting).',
    'status.locked': 'Ondertitels vergrendeld: muisklikken gaan er nu doorheen.', 'status.unlocked': 'Ondertitels ontgrendeld: je kunt ze weer slepen.',
    'stats.lang': 'taal: {name}', 'stats.recog': 'herkenning', 'stats.slow': 'Duurt lang: kies "Snel"',
    'dl.title': 'Model downloaden', 'dl.ask': 'Het model "{name}" (± {mb} MB) staat nog niet op je pc.\n\nHet wordt nu eenmalig gedownload en daarna bewaard. Je hoeft het nooit opnieuw te downloaden.\n\nDoorgaan?',
    # uiterlijk
    'card.preview': 'Voorbeeld', 'card.presets': 'Snelle stijlen', 'card.text': 'Tekst', 'card.bar': 'Ondertitelbalk', 'card.position': 'Positie en gedrag',
    'look.sample': 'Dit is een voorbeeld van je ondertitels.', 'look.preview_note': 'De balk op je scherm gebruikt ook de doorzichtigheid. Klik op "Toon test op scherm" om het echte resultaat te zien.',
    'preset.classic': 'Klassiek', 'preset.yellow': 'Geel op zwart', 'preset.contrast': 'Hoog contrast', 'preset.text_only': 'Alleen tekst', 'preset.game': 'Gaming (doorzichtig)',
    'look.font': 'Lettertype', 'look.size': 'Grootte', 'look.bold': 'Vetgedrukt', 'look.fg': 'Tekstkleur', 'look.fg_tent': 'Kleur onzekere tekst',
    'look.align': 'Uitlijning', 'look.bg': 'Achtergrondkleur', 'look.opacity': 'Doorzichtigheid', 'look.width': 'Maximale breedte', 'look.lines': 'Aantal regels',
    'look.no_bg': 'Geen achtergrond (alleen tekst)', 'look.no_bg_desc': 'De balk wordt onzichtbaar en alleen de letters blijven over. Randen van de letters kunnen iets hoekiger lijken.',
    'align.left': 'Links', 'align.center': 'Midden', 'align.right': 'Rechts',
    'pos.top': 'Boven', 'pos.middle': 'Midden', 'pos.bottom': 'Onder',
    'opt.click_through': 'Vergrendelen (muis klikt erdoorheen)', 'opt.click_through_desc': 'Handig tijdens gamen of vergaderen. Zet het weer uit met de sneltoets om de balk te kunnen slepen.',
    'opt.topmost': 'Altijd bovenaan', 'opt.topmost_desc': 'De ondertitels blijven zichtbaar boven andere programma\'s, ook tijdens YouTube, vergaderen en games (in venster- of randloos beeld).',
    # transcript
    'card.keep': 'Hoe lang bewaren?', 'keep.off': 'Uit', 'keep.session': 'Hele sessie',
    'keep.hint': 'Alleen in het geheugen, nooit op schijf. Zinnen ouder dan {k} min verdwijnen vanzelf en alles is weg als je de app sluit. Pas als jij op "Opslaan als…" klikt ontstaat er een bestand. Gemarkeerde zinnen (★) blijven staan.',
    'keep.hint_session': 'Alleen in het geheugen, nooit op schijf. Het hele gesprek blijft bewaard totdat je de app sluit of op "Wis nu" klikt. Pas als jij op "Opslaan als…" klikt ontstaat er een bestand.',
    'keep.hint_off': 'Er wordt niets bewaard.',
    'opt.wipe': 'Alles ook meteen wissen zodra ik op Stop druk',
    'search.hint': 'Zoek in het gesprek', 'search.none': 'Niets gevonden.', 'search.count': '{n} gevonden',
    'hist.empty': 'Nog niets bewaard. Zodra er gesproken wordt, verschijnen de zinnen hier. Klik op ☆ om een belangrijke zin te markeren.',
    'hist.info': '{n} zinnen · {m} min', 'hist.marked': '{n} gemarkeerd', 'hist.copied': 'Gekopieerd ✓', 'hist.nothing_copy': 'Niets om te kopiëren',
    'hist.nothing_save': 'Niets om op te slaan', 'hist.saved': 'Opgeslagen ✓', 'hist.failed': 'Mislukt: {e}', 'hist.save_title': 'Transcript opslaan',
    'ft.txt': 'Tekstbestand', 'ft.srt': 'Ondertitelbestand (SRT)',
    'spk.fmt': 'Spreker {n}',
    # samenvatting
    'card.summary': 'Samenvatting en actiepunten',
    'sum.how': 'Na een gesprek maakt de app automatisch een korte samenvatting en een lijst met actiepunten. Dit gebeurt lokaal op je pc, zonder AI-model of internet: de belangrijkste zinnen worden gekozen en taken worden herkend aan woorden als "we moeten", "ik ga" of "can you".',
    'sum.note_ok': 'De samenvatting gebruikt het hele bewaarde gesprek. Markeer zinnen met ☆ in het transcript om ze zeker mee te nemen.',
    'sum.note_off': 'Het transcript staat uit, dus er kan geen samenvatting gemaakt worden. Zet bij Transcript het bewaren aan.',
    'sum.note_limited': 'Let op: je bewaart nu alleen de laatste {k} min van het gesprek. Voor een samenvatting van een lang gesprek kies je "Hele sessie".',
    'sum.empty': 'Nog geen samenvatting. Die verschijnt automatisch als je stopt na een gesprek, of klik op "Maak samenvatting nu".',
    'sum.done': 'Samenvatting gemaakt ✓', 'sum.auto_done': 'Automatisch gemaakt ✓', 'sum.save_title': 'Samenvatting opslaan',
    'sum.title': 'Live Ondertitels · samenvatting · {date}', 'sum.summary': 'Samenvatting', 'sum.actions': 'Actiepunten', 'sum.marked': 'Gemarkeerd',
    'sum.none': 'Er is niets om samen te vatten.', 'sum.topics': 'Onderwerpen:', 'sum.duration': '{n} zinnen over ongeveer {m} min',
    # instellingen
    'card.uilang': 'Taal van de app', 'card.hotkeys': 'Sneltoetsen', 'card.ram': 'RAM-besparing', 'card.speakers': 'Sprekerherkenning', 'card.general': 'Algemeen',
    'hk.desc': 'Werken overal in Windows, ook als een game of ander programma open staat. Klik in een vak en druk de gewenste combinatie in (met Ctrl, Alt of Shift).',
    'hk.enable': 'Sneltoetsen gebruiken', 'hk.toggle': 'Start / stop', 'hk.pause': 'Pauzeren / hervatten', 'hk.hide': 'Ondertitels verbergen', 'hk.lock': 'Vergrendelen (doorklikken)',
    'hk.reset': 'Standaard terugzetten', 'hk.capture': 'Staat een combinatie op "in gebruik", dan gebruikt een ander programma die al. Kies dan een andere.',
    'hk.active': '✓ actief', 'hk.taken': 'in gebruik door ander programma', 'hk.invalid': 'ongeldig (gebruik Ctrl, Alt of Shift + een toets)', 'hk.off': 'uit', 'hk.unsupported': 'alleen op Windows',
    'ram.desc': 'Bepaalt hoeveel geheugen de herkenner mag gebruiken. De grootste besparing zit in de modelkeuze (Snel of Gebalanceerd). Een wijziging geldt bij de volgende start.',
    'ram.normal': 'Normaal', 'ram.normal_sub': 'Beste snelheid', 'ram.eco': 'Zuinig', 'ram.eco_sub': 'Minder RAM, nauwelijks trager', 'ram.max': 'Extra zuinig', 'ram.max_sub': 'Minste RAM',
    'ram.hint_normal': 'Standaard: normale hoeveelheid threads en audiobuffer. Geheugen wordt teruggegeven na 8 s stilte.',
    'ram.hint_eco': 'Zuinig: minder rekendraden en een kortere audiobuffer, geheugen wordt al na 4 s stilte teruggegeven. Vrijwel geen kwaliteitsverlies, zware modellen reageren iets trager.',
    'ram.hint_max': 'Extra zuinig: 1 rekendraad, kortste buffer en het model gaat na 3 minuten stilte uit het geheugen (en laadt vanzelf terug zodra er weer gesproken wordt, met een paar seconden vertraging). Kies bij Snel of Gebalanceerd; Precies en Maximaal worden hierdoor traag.',
    'spk.desc': 'Herkent verschillende stemmen aan toonhoogte en stemkleur. Dit is een eenvoudige methode zonder extra model: het werkt het best bij 2 tot 3 duidelijk verschillende stemmen die niet door elkaar praten.',
    'spk.max': 'Maximaal aantal sprekers', 'spk.sens': 'Gevoeligheid', 'spk.note': 'Hoger = sneller een nieuwe spreker, maar ook meer kans dat één persoon in tweeën wordt gesplitst. Bij stemmen met bijna dezelfde toonhoogte kan de herkenning fouten maken.',
    'opt.auto_summary': 'Automatisch samenvatten bij stoppen', 'opt.auto_summary_desc': 'Maakt na een gesprek (vanaf 6 zinnen) een samenvatting en actiepunten. Niet als "Alles meteen wissen" aan staat.',
    'opt.win_topmost': 'Dit venster altijd bovenaan', 'opt.win_topmost_desc': 'Houdt het besturingsvenster boven andere programma\'s.',
    # opslag
    'card.space': 'Hoeveel ruimte kost dit?', 'card.models': 'Modellen', 'card.cleanup': 'Opruimen',
    'store.models': 'Spraakmodellen: {n}', 'store.prog': 'Programma-onderdelen: {n}', 'store.ram': 'Geheugen (RAM) nu: {n}',
    'store.note': 'Alles wordt maar één keer gedownload en daarna bewaard. Zonder internet werkt de app gewoon; alleen vertalen gebruikt een paar kB internet per zin. Er wordt nooit iets gedownload zonder dat je het ziet.',
    'store.on_pc': '✓ Op je pc · {size}', 'store.not_dl': 'Niet gedownload · ± {mb} MB · {desc}', 'store.downloading': 'Downloaden…',
    'store.downloading_p': 'Downloaden… {p}%', 'store.dl_failed': 'Downloaden mislukt: {e}',
    'clean.old': 'Oude kopie van een vorige versie', 'clean.pip': 'Installatiebestanden van pip',
    'clean.old_desc': 'Staat dubbel op je pc, de app gebruikt het niet meer. Kan veilig weg.', 'clean.pip_desc': 'Kopieën van de installatie. De app heeft ze niet meer nodig.',
    'clean.old_what': 'de oude kopie van de modellen', 'clean.pip_what': 'de bewaarde installatiebestanden van pip',
    'clean.ask': 'Wil je {what} verwijderen?\n\nDe app blijft gewoon werken.',
}

EN = {
    'nav.live': 'Live', 'nav.look': 'Appearance', 'nav.transcript': 'Transcript', 'nav.summary': 'Summary',
    'nav.storage': 'Storage & models', 'nav.settings': 'Settings',
    'ver': 'Version {v}', 'ver_oss': 'Version {v} · open source (MIT)', 'licenses': 'Licenses and attribution',
    'chip.stopped': 'Stopped', 'chip.live': 'Live', 'chip.loading': 'Loading…', 'chip.error': 'Error', 'chip.paused': 'Paused',
    'hero.ready': 'Ready to start', 'hero.loading': 'Starting up…', 'hero.live': 'Subtitles are on',
    'btn.start': 'Start subtitles', 'btn.stop': 'Stop subtitles', 'btn.pause': 'Pause', 'btn.resume': 'Resume',
    'btn.hide': 'Hide subtitles', 'btn.show': 'Show subtitles', 'btn.test': 'Show test on screen', 'btn.reset_pos': 'Reset position',
    'btn.copy': 'Copy', 'btn.copy_marked': 'Copy marked', 'btn.save_as': 'Save as…', 'btn.clear_now': 'Clear now',
    'btn.make_summary': 'Make summary now', 'btn.keep_session': 'Keep the whole conversation',
    'btn.download': 'Download', 'btn.delete': 'Delete', 'btn.busy': 'Working…', 'btn.cleanup': 'Clean up',
    'btn.open_models': 'Open models folder', 'btn.open_prog': 'Open program folder',
    'card.language': 'Language', 'card.audio': 'Audio source', 'card.quality': 'Quality', 'card.display': 'Display',
    'mode.one': 'One direction', 'mode.one_sub': 'Recognize and optionally translate',
    'mode.two': 'Two directions', 'mode.two_sub': 'Translate back and forth automatically',
    'lang.auto': 'Automatic', 'lang.off': 'Off (no translation)', 'lang.spoken': 'Spoken language', 'lang.translate_to': 'Translate to',
    'lang.side_a': 'Language A', 'lang.side_b': 'Language B',
    'lang.two_desc': 'Whoever speaks Language A gets subtitles in Language B, and the other way around. A third language is translated into Language A. The language is detected automatically, only between these two.',
    'lang.same_title': 'Choose two different languages', 'lang.same_desc': 'Language A and Language B are the same. Pick two different languages for Two directions.',
    'hint.lang_tip': 'Tip: choose the language if you know it. It is faster and more accurate than Automatic. Use ⇄ to swap the languages.',
    'audio.desc': 'Where does the sound come from? With Automatic the app listens to both and uses the source that has sound. Your choice is remembered.',
    'audio.auto': 'Automatic', 'audio.auto_sub': 'Picks for you', 'audio.system': 'PC sound', 'audio.system_sub': 'What your PC plays',
    'audio.mic': 'Microphone', 'audio.mic_sub': 'Your voice / the room',
    'audio.k_system': 'PC sound', 'audio.k_mic': 'microphone',
    'audio.remembered': 'Last used: {src}. The app starts with that next time.',
    'audio.active': 'Active now: {src}. This is remembered for next time.',
    'model.tiny': 'Fast', 'model.base': 'Balanced', 'model.small': 'Precise', 'model.turbo': 'Maximum',
    'modelx.tiny.en': 'English - fast', 'modelx.base.en': 'English - balanced', 'modelx.small.en': 'English - precise',
    'modeld.tiny': 'Lowest delay, slightly more mistakes', 'modeld.base': 'Good balance (recommended)',
    'modeld.small': 'More accurate, demands more from your PC', 'modeld.turbo': 'Best quality, very heavy for your PC',
    'modeld.tiny.en': 'English only, faster for English', 'modeld.base.en': 'English only', 'modeld.small.en': 'English only',
    'model.on_pc': '✓ on your PC', 'model.hint_have': 'Already on your PC, no download needed.',
    'model.hint_dl': 'Downloaded the first time (± {mb} MB) and kept afterwards.',
    'model.in_use': 'Model in use', 'model.in_use_desc': 'Stop the subtitles before you delete this model.',
    'model.delete_title': 'Delete model', 'model.delete_ask': 'Delete "{name}" from your PC? You can download it again later.',
    'size.Klein': 'Small', 'size.Normaal': 'Normal', 'size.Groot': 'Large',
    'hint.drag': 'Drag the subtitles with your mouse to another spot.',
    'opt.speakers': 'Recognize speakers (experimental)', 'opt.speakers_desc': 'Shows Speaker 1, Speaker 2… before the text. Works best with 2 to 3 clearly different voices.',
    'hint.hotkeys': 'Hotkeys: {toggle} start/stop · {pause} pause · {hide} hide · {lock} lock (clicks pass through).',
    'status.ready': 'Ready to start.', 'status.stopped': 'Stopped.', 'status.preparing': 'Preparing model…',
    'status.downloading': 'Downloading model… {p}%', 'status.loading': 'Loading model…', 'status.warming': 'Warming up…',
    'status.live': 'Listening ({device})', 'status.ready_in': 'ready in {s} s',
    'status.error': 'Error: {e}', 'status.error_log': 'Recognition error (see log.txt)',
    'status.slim_start': 'One-time cleanup of unneeded components (about 170 MB)…', 'status.slim_done': 'Cleaned up: about 170 MB freed.',
    'status.cleanup_tip': 'Tip: {n} of unneeded files can go (Storage & models → Clean up).',
    'status.model_sleeping': 'Silence: model temporarily removed from memory to save RAM.',
    'status.model_waking': 'Speech heard: reloading the model…',
    'status.summary_ready': 'Summary is ready (see the Summary tab).',
    'status.locked': 'Subtitles locked: mouse clicks now pass through.', 'status.unlocked': 'Subtitles unlocked: you can drag them again.',
    'stats.lang': 'language: {name}', 'stats.recog': 'recognition', 'stats.slow': 'Taking long: choose "Fast"',
    'dl.title': 'Download model', 'dl.ask': 'The model "{name}" (± {mb} MB) is not on your PC yet.\n\nIt will now be downloaded once and kept. You never have to download it again.\n\nContinue?',
    'card.preview': 'Preview', 'card.presets': 'Quick styles', 'card.text': 'Text', 'card.bar': 'Subtitle bar', 'card.position': 'Position and behavior',
    'look.sample': 'This is an example of your subtitles.', 'look.preview_note': 'The bar on your screen also uses the transparency. Click "Show test on screen" to see the real result.',
    'preset.classic': 'Classic', 'preset.yellow': 'Yellow on black', 'preset.contrast': 'High contrast', 'preset.text_only': 'Text only', 'preset.game': 'Gaming (see-through)',
    'look.font': 'Font', 'look.size': 'Size', 'look.bold': 'Bold', 'look.fg': 'Text color', 'look.fg_tent': 'Color of uncertain text',
    'look.align': 'Alignment', 'look.bg': 'Background color', 'look.opacity': 'Transparency', 'look.width': 'Maximum width', 'look.lines': 'Number of lines',
    'look.no_bg': 'No background (text only)', 'look.no_bg_desc': 'The bar becomes invisible and only the letters remain. Letter edges can look slightly more jagged.',
    'align.left': 'Left', 'align.center': 'Center', 'align.right': 'Right',
    'pos.top': 'Top', 'pos.middle': 'Middle', 'pos.bottom': 'Bottom',
    'opt.click_through': 'Lock (mouse clicks pass through)', 'opt.click_through_desc': 'Handy while gaming or in meetings. Turn it off again with the hotkey to be able to drag the bar.',
    'opt.topmost': 'Always on top', 'opt.topmost_desc': 'The subtitles stay visible above other programs, also during YouTube, meetings and games (in windowed or borderless mode).',
    'card.keep': 'How long to keep?', 'keep.off': 'Off', 'keep.session': 'Whole session',
    'keep.hint': 'Only in memory, never on disk. Sentences older than {k} min disappear on their own and everything is gone when you close the app. A file is only created when you click "Save as…". Marked sentences (★) stay.',
    'keep.hint_session': 'Only in memory, never on disk. The whole conversation is kept until you close the app or click "Clear now". A file is only created when you click "Save as…".',
    'keep.hint_off': 'Nothing is kept.',
    'opt.wipe': 'Also clear everything right away when I press Stop',
    'search.hint': 'Search the conversation', 'search.none': 'Nothing found.', 'search.count': '{n} found',
    'hist.empty': 'Nothing kept yet. As soon as someone speaks, the sentences appear here. Click ☆ to mark an important sentence.',
    'hist.info': '{n} sentences · {m} min', 'hist.marked': '{n} marked', 'hist.copied': 'Copied ✓', 'hist.nothing_copy': 'Nothing to copy',
    'hist.nothing_save': 'Nothing to save', 'hist.saved': 'Saved ✓', 'hist.failed': 'Failed: {e}', 'hist.save_title': 'Save transcript',
    'ft.txt': 'Text file', 'ft.srt': 'Subtitle file (SRT)',
    'spk.fmt': 'Speaker {n}',
    'card.summary': 'Summary and action items',
    'sum.how': 'After a conversation the app automatically makes a short summary and a list of action items. This happens locally on your PC, without an AI model or internet: the most important sentences are picked and tasks are recognized by phrases like "we need to", "I will" or "can you".',
    'sum.note_ok': 'The summary uses the whole kept conversation. Mark sentences with ☆ in the transcript to make sure they are included.',
    'sum.note_off': 'The transcript is off, so no summary can be made. Turn on keeping under Transcript.',
    'sum.note_limited': 'Note: you currently only keep the last {k} min of the conversation. For a summary of a long conversation choose "Whole session".',
    'sum.empty': 'No summary yet. It appears automatically when you stop after a conversation, or click "Make summary now".',
    'sum.done': 'Summary made ✓', 'sum.auto_done': 'Made automatically ✓', 'sum.save_title': 'Save summary',
    'sum.title': 'Live Subtitles · summary · {date}', 'sum.summary': 'Summary', 'sum.actions': 'Action items', 'sum.marked': 'Marked',
    'sum.none': 'There is nothing to summarize.', 'sum.topics': 'Topics:', 'sum.duration': '{n} sentences over about {m} min',
    'card.uilang': 'App language', 'card.hotkeys': 'Hotkeys', 'card.ram': 'RAM saving', 'card.speakers': 'Speaker recognition', 'card.general': 'General',
    'hk.desc': 'They work everywhere in Windows, even with a game or another program open. Click a box and press the combination you want (with Ctrl, Alt or Shift).',
    'hk.enable': 'Use hotkeys', 'hk.toggle': 'Start / stop', 'hk.pause': 'Pause / resume', 'hk.hide': 'Hide subtitles', 'hk.lock': 'Lock (click through)',
    'hk.reset': 'Restore defaults', 'hk.capture': 'If a combination says "in use", another program already uses it. Pick a different one.',
    'hk.active': '✓ active', 'hk.taken': 'in use by another program', 'hk.invalid': 'invalid (use Ctrl, Alt or Shift + a key)', 'hk.off': 'off', 'hk.unsupported': 'Windows only',
    'ram.desc': 'Decides how much memory the recognizer may use. The biggest saving is the model choice (Fast or Balanced). A change applies at the next start.',
    'ram.normal': 'Normal', 'ram.normal_sub': 'Best speed', 'ram.eco': 'Economy', 'ram.eco_sub': 'Less RAM, barely slower', 'ram.max': 'Extra economy', 'ram.max_sub': 'Least RAM',
    'ram.hint_normal': 'Default: normal number of threads and audio buffer. Memory is returned after 8 s of silence.',
    'ram.hint_eco': 'Economy: fewer compute threads and a shorter audio buffer, memory is returned after just 4 s of silence. Almost no quality loss, heavy models respond slightly slower.',
    'ram.hint_max': 'Extra economy: 1 compute thread, shortest buffer, and the model leaves memory after 3 minutes of silence (it reloads by itself when someone speaks again, with a delay of a few seconds). Choose Fast or Balanced; Precise and Maximum become slow.',
    'spk.desc': 'Recognizes different voices by pitch and tone. This is a simple method without an extra model: it works best with 2 to 3 clearly different voices that do not talk over each other.',
    'spk.max': 'Maximum number of speakers', 'spk.sens': 'Sensitivity', 'spk.note': 'Higher = a new speaker is detected sooner, but a single person is also more likely to be split in two. Voices with nearly the same pitch can be mixed up.',
    'opt.auto_summary': 'Summarize automatically when stopping', 'opt.auto_summary_desc': 'After a conversation (from 6 sentences) it makes a summary and action items. Not when "Clear everything right away" is on.',
    'opt.win_topmost': 'Keep this window on top', 'opt.win_topmost_desc': 'Keeps the control window above other programs.',
    'card.space': 'How much space does this take?', 'card.models': 'Models', 'card.cleanup': 'Clean up',
    'store.models': 'Speech models: {n}', 'store.prog': 'Program components: {n}', 'store.ram': 'Memory (RAM) now: {n}',
    'store.note': 'Everything is downloaded only once and kept. The app works fine without internet; only translation uses a few kB of internet per sentence. Nothing is ever downloaded without you seeing it.',
    'store.on_pc': '✓ On your PC · {size}', 'store.not_dl': 'Not downloaded · ± {mb} MB · {desc}', 'store.downloading': 'Downloading…',
    'store.downloading_p': 'Downloading… {p}%', 'store.dl_failed': 'Download failed: {e}',
    'clean.old': 'Old copy from a previous version', 'clean.pip': 'Installation files from pip',
    'clean.old_desc': 'It is on your PC twice, the app no longer uses it. Safe to remove.', 'clean.pip_desc': 'Copies of the installation. The app no longer needs them.',
    'clean.old_what': 'the old copy of the models', 'clean.pip_what': 'the saved installation files from pip',
    'clean.ask': 'Do you want to delete {what}?\n\nThe app keeps working.',
}

STR = {'nl': NL, 'en': EN}
