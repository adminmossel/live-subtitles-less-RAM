"""Slim transcript: zoeken, samenvatting en actiepunten. Alles lokaal, zonder AI-model en zonder internet.

De samenvatting is "extractief": de belangrijkste zinnen uit het gesprek worden gekozen (op basis van hoe vaak
de kernwoorden voorkomen, en met voorrang voor zinnen die jij hebt gemarkeerd). Het schrijft dus geen nieuwe
tekst. Actiepunten worden herkend aan vaste signaalwoorden ("we moeten", "ik ga", "can you", "deadline", ...).
Een entry is een dict met: text, wall, spk (int of None), mark (bool), lang (str of None), tr (str of None).
"""
import re
import time
from collections import Counter

STOP = set('''
de het een en van ik je jij we wij ze zij hij zij dat die dit deze is zijn was waren ben bent heb hebt heeft hebben had
te op in aan met voor naar om als maar ook nog wel niet geen er dan toch dus zo nu ja nee oh uh uhm eh ehm
kan kun kunnen zou zal zullen moet moeten wil willen mag mogen ga gaan gaat deed doen doet gedaan worden wordt werd
bij uit over door tot ons onze mijn jouw uw hun haar zijn al wat wie wanneer waar hoe waarom welke hier daar
the a an and of to in on at for with from by is are was were be been being am i you he she it we they them his her
its our your their this that these those there here have has had do does did done will would shall should can could
may might must not no yes so but or if then than too very just also really like well okay ok yeah oh um uh
what who when where why how which about into over after before up down out off again more most some any all
'''.split())

# signaalwoorden voor actiepunten (Nederlands en Engels)
ACTION_PATTERNS = [
    r'\bwe moeten\b', r'\bik moet\b', r'\bje moet\b', r'\bjullie moeten\b', r'\bmoeten we\b', r'\bmoet ik\b',
    r'\bik ga\b', r'\bwe gaan\b', r'\bik zal\b', r'\bwe zullen\b', r'\bik neem\b', r'\bik regel\b', r'\bik pak\b',
    r'\bik stuur\b', r'\bik mail\b', r'\bik bel\b', r'\bik plan\b', r'\bik check\b', r'\bik kijk\b',
    r'\bkun je\b', r'\bkan je\b', r'\bkunnen jullie\b', r'\bwil je\b', r'\bzou je\b', r'\bgraag\b', r'\bvergeet niet\b',
    r'\bdeadline\b', r'\buiterlijk\b', r'\bvoor (maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag|morgen|volgende week)\b',
    r'\bactiepunt\b', r'\bafspraak\b', r'\bvolgende stap\b', r'\bopvolgen\b', r'\bin de gaten houden\b',
    r'\bwe need to\b', r'\bi need to\b', r'\byou need to\b', r'\bwe have to\b', r'\bi have to\b', r'\bwe should\b', r'\bwe must\b',
    r'\bi will\b', r"\bi'll\b", r"\bwe'll\b", r'\bwe will\b', r"\bi'm going to\b", r"\bwe're going to\b", r'\bi am going to\b',
    r'\bcan you\b', r'\bcould you\b', r'\bwould you\b', r'\bplease\b', r"\bdon't forget\b", r'\bdo not forget\b',
    r'\bby (monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|next week|end of (the )?(day|week|month))\b',
    r'\baction item\b', r'\bnext step\b', r'\bfollow up\b', r'\bfollow-up\b', r"\blet's\b", r'\blet us\b', r'\bto-?do\b',
]
_ACTION = re.compile('|'.join(ACTION_PATTERNS), re.I)
# vragen aan jezelf of nietszeggende vragen tellen niet als actiepunt
_NOT_ACTION = re.compile(r'^\s*(ok|okay|ja|nee|yes|no|thanks|thank you|bedankt|dank je)\W*$', re.I)


def words(text): return [w for w in re.findall(r"[\w']+", text.lower()) if len(w) > 2 and w not in STOP and not w.isdigit()]


def spk_name(spk, fmt='Spreker {n}'):
    return '' if spk is None else fmt.format(n=spk + 1)


def search(entries, query):
    """Geeft de entries waarvan de tekst (of de vertaling) de zoekterm bevat. Hoofdletters maken niet uit."""
    q = (query or '').strip().lower()
    if not q: return list(entries)
    terms = q.split()
    return [e for e in entries if all(t in (e['text'] + ' ' + (e.get('tr') or '')).lower() for t in terms)]


def summarize(entries, max_sentences=5):
    """Kiest de belangrijkste zinnen (in de volgorde van het gesprek). Gemarkeerde zinnen krijgen voorrang."""
    ents = [e for e in entries if e['text'].strip()]
    if not ents: return []
    freq = Counter(w for e in ents for w in words(e['text']))
    top = freq.most_common(1)[0][1] if freq else 1
    scored = []
    for i, e in enumerate(ents):
        ws = words(e['text'])
        n = len(e['text'].split())
        if n < 4 and not e.get('mark'): continue                         # te kort om iets te zeggen
        score = sum(freq[w] / top for w in set(ws)) / (len(set(ws)) ** 0.5 + 1)
        score *= 1.0 + min(0.3, n / 60)                                  # iets langere zinnen bevatten meer informatie
        if re.search(r'\d', e['text']): score *= 1.15                    # cijfers en data zijn vaak belangrijk
        if _ACTION.search(e['text']): score *= 1.2
        if e.get('mark'): score += 10                                    # door jou gemarkeerd: altijd mee
        scored.append((score, i))
    if not scored: return []
    k = min(max_sentences, max(3, len(ents) // 5))
    picked = sorted(i for _, i in sorted(scored, reverse=True)[:k])
    return [ents[i] for i in picked]


def action_items(entries):
    """Zinnen die op een taak, afspraak of verzoek lijken."""
    out, seen = [], set()
    for e in entries:
        t = e['text'].strip()
        if len(t.split()) < 3 or _NOT_ACTION.match(t): continue
        if _ACTION.search(t) and t.lower() not in seen:
            seen.add(t.lower()); out.append(e)
    return out[:12]


def keywords(entries, n=6):
    c = Counter(w for e in entries for w in words(e['text']))
    return [w for w, k in c.most_common(n) if k >= 2]


def _clock(e): return time.strftime('%H:%M', time.localtime(e['wall']))


def format_entry(e, spk_fmt='Spreker {n}'):
    who = spk_name(e.get('spk'), spk_fmt)
    return f'[{_clock(e)}] ' + (f'{who}: ' if who else '') + e['text']


def build_summary_text(entries, labels, spk_fmt='Spreker {n}', max_sentences=5):
    """Volledige samenvatting als platte tekst. labels: dict met 'title', 'summary', 'actions', 'marked',
    'none', 'topics', 'duration' (vertaalde koppen)."""
    entries = list(entries)
    if not entries: return labels['none'] + '\n'
    lines = [labels['title'].format(date=time.strftime('%d-%m-%Y %H:%M')), '']
    mins = max(0.1, (entries[-1]['wall'] - entries[0]['wall']) / 60)
    kw = keywords(entries)
    lines.append(labels['duration'].format(n=len(entries), m=f'{mins:.0f}'))
    if kw: lines.append(labels['topics'] + ' ' + ', '.join(kw))
    lines += ['', labels['summary'].upper()]
    for e in summarize(entries, max_sentences): lines.append('• ' + format_entry(e, spk_fmt))
    acts = action_items(entries)
    lines += ['', labels['actions'].upper()]
    lines += ['☐ ' + format_entry(e, spk_fmt) for e in acts] if acts else ['–']
    marked = [e for e in entries if e.get('mark')]
    if marked:
        lines += ['', labels['marked'].upper()] + ['★ ' + format_entry(e, spk_fmt) for e in marked]
    return '\n'.join(lines) + '\n'
