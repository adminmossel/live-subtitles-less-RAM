# Zo breng je Live Ondertitels uit (gratis)

Je hebt nodig: een gratis GitHub-account. Geen creditcard.

## 1. Eenmalig voorbereiden
1. Maak een account op github.com en zet **tweestapsverificatie** aan (nodig voor ondertekening later).
2. Klik op **New repository**, noem hem `LiveOndertitels`, kies **Public** en maak hem aan.
3. Upload alle bestanden uit deze map (sleep ze in de browser, inclusief de mappen `.github`, `packaging` en `docs`).
4. Vul je naam in bij **LICENSE** en **CODE_SIGNING.md** (zoek op `<JOUW`).

## 2. Testbouw (nog niet publiceren)
1. Ga naar het tabblad **Actions**, kies **Release** en klik op **Run workflow**.
2. Na ongeveer 10 minuten staat onder het resultaat een **installer-unsigned** download. Installeer die op een pc en test.
3. Mislukt de bouw? Open de mislukte stap, kopieer de rode tekst en stuur die naar Claude. De eerste bouw op Windows kan een kleine aanpassing nodig hebben.

## 3. Publiceren
1. Ga naar **Releases**, kies **Draft a new release**, maak een nieuwe tag `v1.0.0` aan en klik op **Publish release**.
2. De workflow bouwt opnieuw en voegt `LiveOndertitels-Setup-1.0.0.exe` en `SHA256.txt` toe aan de release.
3. Deel de link naar de Releases-pagina.

## 4. Gratis ondertekenen aanvragen (SignPath Foundation)
Dit voorkomt de Windows-waarschuwingen en is nodig voor pc's met Smart App Control.
1. Ga naar signpath.org en dien een aanvraag in voor het open-sourceprogramma. Je repository is publiek en heeft een MIT-licentie, een README, PRIVACY.md en CODE_SIGNING.md.
2. Goedkeuring is niet gegarandeerd en kan even duren.
3. Na goedkeuring: zet in GitHub onder Settings > Secrets and variables > Actions het secret `SIGNPATH_API_TOKEN` en de variabelen `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG` en `SIGNPATH_ENABLED=true`.
4. Stel in SignPath de artefactconfiguratie in. Laat Claude helpen als je het scherm laat zien.

## Goed om te weten
- Microsoft Defender kan een nieuw programma soms ten onrechte als verdacht markeren. Je kunt dat gratis melden bij Microsoft (Security Intelligence, "Submit a file") zodat het wordt vrijgegeven.
- Vertalen gebruikt nu een onofficiële Google-route. Dat is prima voor eigen gebruik, maar zet vertalen liever uit of vervang het door offline vertalen voordat je het breed aanbiedt.
