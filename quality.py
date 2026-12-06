"""Kwaliteitsfilters voor de spraakherkenning: houdt verzonnen tekst ("Muziek", "♪", "Ondertitels door ...") tegen.

Whisper heeft de gewoonte om bij muziek, ruis of stilte tekst te verzinnen. Hier wordt dat op drie manieren afgevangen:
1. per zin: te onzeker, te veel kans op "geen spraak" of een herhalingslus -> weggooien;
2. per woord: heel lage waarschijnlijkheid -> weggooien;
3. op de hele tekst: bekende verzinsels (muziek, applaus, kijkers bedanken, ondertitelcredits) -> weggooien.
"""
import re

import numpy as np

_SOUND = r'(muziek|music|musik|musique|m[uú]sica|musica|applaus|applause|gelach|laughter|stilte|silence|geluid|sound|zang|singing|instrumental|intro|outro)'
HALLUCINATIONS = [
    r'^[\W_]*$',                                                    # alleen leestekens of ♪ ♫
    r'^[\W_]*' + _SOUND + r'[\W_]*$',                               # losse "Muziek", "♪ Muziek ♪", "Applaus."
    r'^[\[\(\*♪♫\W]*' + _SOUND + r'\b.*[\]\)\*♪♫]\W*$',            # [Muziek speelt], (music), *applause*
    r'^\[.*\]$', r'^\(.*\)$', r'^\*.*\*$',
    r'^[♪♫#]', r'[♪♫]\W*$',                                         # begint of eindigt op een muzieknoot
    r'thanks? (you )?for (watching|listening)', r'^thank you( so much)?\.?$', r'^you\.?$', r'^bye\.?$',
    r'bedankt voor (het )?(kijken|luisteren)', r'tot (de )?volgende (keer|video|aflevering)', r'abonneer', r'like en (abonneer|deel)',
    r'ondertitel(s|ing)? (door|van|gemaakt|verzorgd)', r'ondertiteld door', r'vertaling door', r'subtitles? (by|made|provided)', r'translated by',
    r'amara\.org', r'untertitel', r'sous-titr', r'subt[ií]tulos', r'https?://', r'www\.', r'\.(com|nl|org)\b', r'copyright', r'all rights reserved',
]
_HALLU = [re.compile(p, re.I) for p in HALLUCINATIONS]

MIN_WORD_PROB = 0.12          # woorden waar het model zelf nauwelijks in gelooft


def is_hallucination(text):
    t = (text or '').strip()
    return bool(t) and any(p.search(t) for p in _HALLU)


def is_loop(text):
    """Herhalingslus zoals 'ja ja ja ja ja ja' of dezelfde zin steeds opnieuw."""
    w = re.findall(r"[\w']+", (text or '').lower())
    if len(w) >= 6 and len(set(w)) <= 2: return True
    run = best = 1
    for a, b in zip(w, w[1:]):
        run = run + 1 if a == b else 1; best = max(best, run)
    if best >= 5: return True
    for n in (2, 3, 4):                                             # dezelfde groep woorden minstens 4x achter elkaar
        if len(w) >= n * 4:
            for i in range(len(w) - n * 4 + 1):
                g = w[i:i + n]
                if all(w[i + k * n:i + (k + 1) * n] == g for k in range(4)): return True
    return False


def segment_ok(sg):
    """Is deze zin betrouwbaar genoeg? (sg: faster-whisper segment)"""
    nsp = getattr(sg, 'no_speech_prob', 0.0) or 0.0
    lp = getattr(sg, 'avg_logprob', 0.0)
    cr = getattr(sg, 'compression_ratio', 1.0) or 1.0
    if nsp > 0.6 and lp < -0.7: return False                        # waarschijnlijk geen spraak
    if lp < -1.3: return False                                      # model is erg onzeker
    if cr > 2.6: return False                                       # herhalingslus
    return True


def filter_words(words, probs):
    """words: [(start, end, text)], probs: waarschijnlijkheden. Geeft de bruikbare woorden terug (of niets)."""
    keep = [(w, p) for w, p in zip(words, probs) if p >= MIN_WORD_PROB]
    out = [w for w, _ in keep]
    text = ' '.join(w[2].strip() for w in out)
    if not out or is_hallucination(text) or is_loop(text): return [], []
    return out, [p for _, p in keep]


def normalize_gain(audio, target=0.5, max_gain=8.0):
    """Versterkt zacht geluid zodat het model het beter kan verstaan. Maakt nooit zachter en clipt niet."""
    a = np.asarray(audio, np.float32)
    if len(a) == 0: return a
    p = float(np.percentile(np.abs(a), 99.5))
    if p < 0.004 or p >= target: return a                           # (bijna) stilte of al luid genoeg
    return np.clip(a * min(max_gain, target / p), -1.0, 1.0)


# ---- controle op twijfel en onzin (snel: alleen rekenwerk op de uitkomst, geen extra model)
LATIN_LANGS = {'nl', 'en', 'de', 'fr', 'es', 'it', 'pt', 'tr', 'pl'}
STABLE_PROB = 0.5             # onzekere woorden worden pas getoond als ze bevestigd zijn (voorkomt heen-en-weer springen)


def mean(probs): return sum(probs) / len(probs) if probs else 0.0


def script_ok(text, lang):
    """Chinese, Russische of Arabische tekens in een tekst die Latijns hoort te zijn: klassieke Whisper-fout bij ruis of muziek."""
    if lang not in LATIN_LANGS or not text: return True
    letters = [c for c in text if c.isalpha()]
    if not letters: return True
    bad = sum(1 for c in letters if ord(c) > 0x24F and not (0x1E00 <= ord(c) <= 0x1EFF))
    return bad / len(letters) < 0.25


def doubtful(probs):
    """Is dit resultaat onzeker genoeg om het nog één keer, nauwkeuriger, te laten controleren?"""
    if len(probs) < 3: return False
    return mean(probs) < 0.62 or sum(1 for p in probs if p < 0.4) / len(probs) >= 0.3


def stable_prefix(buffer, probmap, threshold=STABLE_PROB):
    """Van de voorlopige woorden alleen het stuk vooraan tonen dat het model zeker genoeg vindt."""
    out = []
    for w in buffer:
        if probmap.get(round(w[0], 2), 1.0) < threshold: break
        out.append(w)
    return out
