# Live Ondertitels

Ondertitelt en vertaalt al het geluid van je Windows-pc, live, gratis en lokaal. Je geluid verlaat je pc nooit.
Werkt met alles wat je pc afspeelt: YouTube, Netflix, Teams, een video op je schijf. Ook met oortjes in.

*Live subtitles for everything your Windows PC plays. Free, local and private.*

## Downloaden en starten
1. Ga naar **[Releases](../../releases/latest)** en download **LiveOndertitels-Setup-x.y.z.exe**.
2. Dubbelklik, klik op Volgende en daarna op Voltooien. Je krijgt een icoon in het startmenu en op je bureaublad.
3. Open de app, kies je taal en klik op **Start ondertitels**. De eerste keer vraagt de app toestemming om een spraakmodel te downloaden (eenmalig, 75 tot 145 MB).

### Windows geeft een waarschuwing?
- **"Windows heeft uw pc beschermd" (SmartScreen):** klik op *Meer informatie* en daarna op *Toch uitvoeren*. Dit gebeurt bij nieuwe programma's die Windows nog niet kent.
- **"Smart App Control" blokkeert het programma:** deze beveiliging staat op sommige nieuwe Windows 11-pc's aan en laat alleen ondertekende of bekende programma's toe. Zodra een release is ondertekend (zie CODE_SIGNING.md) werkt dat zonder gedoe. Tot die tijd kun je het programma niet starten met Smart App Control aan.
- Download het installatieprogramma alleen van deze Releases-pagina. Naast het bestand staat een SHA256-controlesom.

## Wat kan het
- Automatische taalherkenning of kies zelf je taal. Vertalen is optioneel.
- Witte tekst is definitief en springt niet terug. Grijze tekst is nog onzeker.
- Transcript van de laatste 1 tot 30 minuten (of de hele sessie), alleen in het geheugen. Kopieer of sla op als .txt of .srt wanneer jij dat wilt.
- Laat zien hoeveel opslag en RAM het gebruikt. Modellen verwijderen kan met één klik.

### Nieuw in 1.1
- **Taalkeuze bij eerste start:** Nederlands of English; later te wijzigen bij Instellingen.
- **Overzichtelijke interface** met vijf tabbladen in gewone Windows-stijl: Ondertitels, Uiterlijk, Transcript, Samenvatting en Instellingen (met modellen en opslag onderaan).
- **Betere basiskwaliteit:** verzonnen tekst bij muziek of ruis ("Muziek", ♪, "Ondertitels door…", herhalingslussen) wordt eruit gefilterd, zacht geluid wordt automatisch versterkt en de zoekbreedte past zich aan de snelheid van je pc aan.
- **Snellere automatische taalherkenning:** bij *Automatisch* zet de app de taal vast zodra hij er zeker van is (meestal na de eerste zin) in plaats van pas na meerdere rondes.
- **Tekst opschonen** (aan/uit): hoofdletters, spaties, leestekens, stopwoordjes (uh, uhm) en dubbele woorden. Dit is een snelle opschoonstap; een echte grammaticacontrole of herformulering is bewust niet toegevoegd, omdat dat een extra taalmodel vraagt en live ondertitels trager en zwaarder maakt.
- **Audiobron:** standaard pc-geluid (zoals vroeger). Microfoon en Automatisch (beta) kies je zelf.
- **Zwevende ondertitelbalk** boven andere programma's, met instelbare grootte, positie en kleuren. Optioneel *vergrendelen*, zodat muisklikken erdoorheen gaan.
- **Ondertitelontwerper:** lettertype, grootte, vet, tekstkleur, achtergrond, doorzichtigheid (of alleen tekst), breedte, aantal regels, uitlijning en snelle stijlen. Met "Toon test op scherm" zie je direct het echte resultaat.
- **Live vertalen in twee richtingen** (bijvoorbeeld Nederlands ⇄ Engels): de taal wordt per zin herkend en naar de andere taal vertaald. Of één richting met een ⇄-knop om de talen om te wisselen.
- **Sprekerherkenning (experimenteel):** "Spreker 1", "Spreker 2"… op basis van toonhoogte en stemkleur, zonder extra model. Werkt het best bij 2 tot 3 duidelijk verschillende stemmen die niet door elkaar praten; bij bijna gelijke stemmen kan het fout gaan.
- **Slim transcript:** zoeken (gevonden woorden gemarkeerd), belangrijke zinnen markeren met ★ (die blijven bewaard), alles of alleen gemarkeerd kopiëren, opslaan met sprekers.
- **Automatische audiobron:** de app luistert naar pc-geluid én microfoon en gebruikt de bron met geluid. De laatst gebruikte bron wordt onthouden. Of kies zelf.
- **Automatische samenvatting en actiepunten** na een gesprek. Lokaal en zonder AI-model: de belangrijkste zinnen worden gekozen en taken worden herkend aan signaalwoorden ("we moeten", "ik ga", "can you", "deadline"). Dit is een hulpmiddel, geen perfecte samenvatting.
- **Sneltoetsen** (overal in Windows): `Ctrl+Alt+S` start/stop, `Ctrl+Alt+P` pauzeren, `Ctrl+Alt+H` verbergen, `Ctrl+Alt+L` vergrendelen. Zelf aanpasbaar.
- **RAM-besparing:** Normaal, Zuinig of Extra zuinig (minder threads, kortere buffer en het model gaat na 3 min stilte uit het geheugen). De grootste besparing blijft de modelkeuze.

**Let op bij games:** de balk blijft boven games die in *venster* of *randloos venster* draaien. Bij *exclusief volledig scherm* kan Windows geen venster van een ander programma erboven tonen.

### Nauwkeuriger maken
De nauwkeurigheid hangt vooral af van het **model**. Dit zegt de beschikbare literatuur en documentatie van Whisper en `faster-whisper`:
- **Modelgrootte telt het zwaarst**, vooral buiten het Engels. Voor Nederlands zijn *Snel* (tiny) en *Gebalanceerd* (base) vaak te onnauwkeurig; *Precies* (small) is een redelijke ondergrens en *Maximaal* (large-v3-turbo) is het nauwkeurigst maar zwaar. De app meet hoe snel je pc is en geeft een tip als er ruimte over is voor een groter model.
- **Kies de gesproken taal** als je die weet: dat is nauwkeuriger en sneller dan *Automatisch*. Voor Engels gebruikt de app automatisch de Engelse modellen.
- **Nauwkeurigheid (zoekbreedte):** *Beter* en *Best* laten het model meer mogelijke zinnen vergelijken. Dat helpt, maar kost rekentijd.
- **Eigen woorden en namen:** vul namen of vakwoorden in die vaak fout gaan (doorgegeven als `hotwords`).
- **Goed geluid:** zacht geluid wordt automatisch versterkt, en verzonnen tekst bij muziek of ruis wordt gefilterd.
- **Snelle nacheck bij twijfel (zonder stotter):** is het model onzeker over een stukje, dan controleert het dat direct nog één keer met bredere zoekbreedte en neemt de zekerste uitkomst. Dit gebeurt alleen bij twijfel en alleen als je pc snel genoeg is. Onzekere woorden verschijnen pas als ze bevestigd zijn (*Stabiele weergave*), en tekst in het verkeerde alfabet (bijvoorbeeld Chinese tekens in een Nederlandse zin) wordt weggefilterd.
- Bewust niet toegevoegd: automatische grammaticacorrectie of herformulering. Dat vraagt een tweede taalmodel en maakt live ondertitels merkbaar trager en zwaarder. Er is wel een snelle opschoonstap (*Tekst opschonen*).

### Logo's en Store-afbeeldingen
- `python tools/make_assets.py` maakt alle logoformaten (Store, MSIX, taakbalk, alle schermschalen) uit `icon.png`, zonder het ontwerp te wijzigen (alleen schalen en verliesvrij comprimeren). De huidige bron is 256x256 px: heb je het origineel in hogere resolutie, geef dat mee met `--source` voor maximale scherpte.
- `python tools/make_screenshots.py` opent de echte app met voorbeeldgegevens en maakt Store-screenshots (1920x1080, NL en EN) in `store-screenshots/`. Draai dit op Windows, zodat de afbeeldingen het echte uiterlijk tonen.

## Over
Gemaakt door **Tygo Massalt** uit Meppel.
- Microsoft Store: https://apps.microsoft.com/detail/9N22473SPQ9L
- Broncode: https://github.com/adminmossel/live-subtitles-less-RAM

## Privacy
Alles gebeurt op je eigen pc. Zie [PRIVACY.md](PRIVACY.md).

## Zelf bouwen
```
pip install --no-deps faster-whisper tokenizers
pip install -r requirements.txt -r requirements-build.txt
python app.py              # direct starten
python app.py --selftest   # controleer alle onderdelen
python -m unittest discover -s tests -v   # tests (geen microfoon of scherm nodig)
./packaging/build.ps1      # bouw de installeerbare versie (Windows)
./packaging/build-msix.ps1 -Version 1.1.0.0   # bouw de MSIX voor de Microsoft Store (Windows + SDK)
```
De release wordt automatisch gebouwd door GitHub Actions bij het pushen van een tag `v*`.

## Licentie
MIT (zie [LICENSE](LICENSE)). Bronvermelding van gebruikte onderdelen: [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).
