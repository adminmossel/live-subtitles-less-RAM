# Live Ondertitels

<a href="https://get.microsoft.com/installer/download/9n22473spq9l?referrer=appbadge" target="_self" >
	<img src="https://get.microsoft.com/images/en-us%20dark.svg" width="200"/>
</a>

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
- Transcript van de laatste 1 tot 30 minuten, alleen in het geheugen. Kopieer of sla op als .txt of .srt wanneer jij dat wilt.
- Laat zien hoeveel opslag en RAM het gebruikt. Modellen verwijderen kan met één klik.

## Privacy
Alles gebeurt op je eigen pc. Zie [PRIVACY.md](PRIVACY.md).

## Zelf bouwen
```
pip install --no-deps faster-whisper tokenizers
pip install -r requirements.txt -r requirements-build.txt
python app.py              # direct starten
python app.py --selftest   # controleer alle onderdelen
./packaging/build.ps1      # bouw de installeerbare versie (Windows)
```
De release wordt automatisch gebouwd door GitHub Actions bij het pushen van een tag `v*`.

## Licentie
MIT (zie [LICENSE](LICENSE)). Bronvermelding van gebruikte onderdelen: [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).

<a href="https://get.microsoft.com/installer/download/9n22473spq9l?referrer=appbadge" target="_self" >
	<img src="https://get.microsoft.com/images/en-us%20dark.svg" width="200"/>
</a>
