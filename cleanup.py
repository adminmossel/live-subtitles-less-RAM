"""Razendsnel opschonen van ondertiteltekst (microseconden, geen extra model, geen extra geheugen).

Dit is geen grammaticacontrole of herformulering: dat vraagt een tweede taalmodel, en dat maakt live ondertitels
tragend en zwaar. Wat het wel doet: hoofdletters aan het begin van zinnen, spaties en leestekens rechtzetten,
stopwoordjes weglaten (uh, uhm, eh) en dubbele korte woorden samenvoegen ("de de" wordt "de")."""
import re

FILLERS = {'uh', 'uhh', 'uhm', 'uhhm', 'um', 'umm', 'eh', 'ehh', 'ehm', 'euh', 'erm', 'hmm', 'hm', 'mmm', 'mm', 'ah', 'eeh', 'ee'}
_SHORT_DUP = {'de', 'het', 'een', 'en', 'is', 'in', 'op', 'te', 'ik', 'je', 'we', 'ze', 'dat', 'die', 'dit', 'van', 'met', 'om', 'er', 'aan', 'voor',
              'the', 'a', 'an', 'and', 'is', 'in', 'on', 'to', 'i', 'you', 'we', 'it', 'that', 'of', 'for', 'with', 'at', 'my', 'your'}
_SPACE_BEFORE = re.compile(r'\s+([,.;:!?…])')
_NO_SPACE_AFTER = re.compile(r'([,;:!?])(?=[^\s\d,;:!?"\')\]])')
_CAP = re.compile(r'(^|[.!?…]\s+)([a-zà-ÿ])')


def tidy(text, fillers=True):
    if not text: return text
    words = text.split()
    out = []
    for w in words:
        core = re.sub(r'^\W+|\W+$', '', w).lower()
        if fillers and core in FILLERS:
            if out and w[-1:] in '.!?…' and out[-1][-1:] not in '.!?…': out[-1] += w[-1]       # het zinseinde van het stopwoordje blijft
            continue
        if out and core and core in _SHORT_DUP and re.sub(r'^\W+|\W+$', '', out[-1]).lower() == core: 
            out[-1] = w if w[-1:] in '.!?…,' else out[-1]; continue
        out.append(w)
    s = ' '.join(out)
    s = _SPACE_BEFORE.sub(r'\1', s)
    s = _NO_SPACE_AFTER.sub(r'\1 ', s)
    return _CAP.sub(lambda m: m.group(1) + m.group(2).upper(), s)
