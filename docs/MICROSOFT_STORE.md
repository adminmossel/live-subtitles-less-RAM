# Microsoft Store / MSIX-voorbereiding

Deze route is bedoeld voor publicatie van **Live Ondertitels als MSIX** in de Microsoft Store. De bestaande Inno Setup/EXE-release blijft ongewijzigd.

## Status

- [x] Geïsoleerde voorbereidingsbranch aangemaakt: `store-msix-prep`
- [x] MSIX-manifesttemplate toegevoegd
- [x] Buildscript toegevoegd dat de bestaande PyInstaller-map verpakt
- [x] Partner Center-account en app-reservering afronden
- [x] De exacte pakketidentiteit invullen vanuit Partner Center
- [ ] Eerste MSIX-build uitvoeren op Windows en valideren
- [ ] Installatie en alle app-functies testen
- [ ] Store-listing, privacyverklaring en certificering afronden

## Wat we uit Partner Center nodig hebben

De identiteit is ontvangen uit Partner Center voor **Live Subtitles windows**:

- **Package/Identity Name** → `Adminmossel.LiveSubtitleswindows`
- **Publisher** → `CN=7A03EAC1-C9E9-403E-BCAE-F99A17FBF897`
- **Publisher display name** → `Adminmossel`
- **Package Family Name** → `Adminmossel.LiveSubtitleswindows_m7bgmk6q8spag`
- **Store ID** → `9N22473SPQ9L`
- **Store-pagina** → https://apps.microsoft.com/detail/9N22473SPQ9L

Deze waarden zijn geen zelfgekozen namen: ze moeten exact overeenkomen met Partner Center. De Store-reservering moet ook de naam **Live Ondertitels** toestaan.

## Een MSIX bouwen

Op een Windows-pc met Python/build dependencies en de Windows 10/11 SDK:

```powershell
./packaging/build-msix.ps1 -Version 1.1.0.0
```

Het pakket verschijnt in `dist/msix/`. Het script bouwt eerst de bestaande PyInstaller-app, maakt de MSIX-afbeeldingsbestanden, vult het manifest in en voert MakeAppx-validatie uit.

Het pakket wordt **niet lokaal ondertekend**. Voor een MSIX die via de Microsoft Store wordt ingediend, ondertekent Microsoft het pakket na goedkeuring. Een lokaal zelfondertekend testpakket is een ander scenario en is niet bedoeld voor Store-upload.

## Technische aandachtspunten om te testen

De applicatie is een klassieke Windows-desktopapp (Tkinter/PyInstaller) en gebruikt WASAPI-loopback voor systeemaudio. Daarom declareert het manifest `runFullTrust`. `internetClient` is nodig voor de optionele downloads van spraakmodellen en vertaling. Sinds versie 1.1 declareert het manifest ook `microphone` (DeviceCapability), omdat de app optioneel de microfoon gebruikt (audiobron Automatisch of Microfoon). De Store-listing en privacyverklaring moeten dat noemen. De package-identiteit (Name, Publisher) is daarbij niet gewijzigd.

De volgende zaken moeten op een echte Windows-installatie uit de Store worden gecontroleerd:

1. De app start via het Store Startmenu-item.
2. WASAPI-loopback vindt het standaard afspeelapparaat en ondertitelt pc-audio, ook met oortjes.
3. Modeldownload vanaf Hugging Face werkt en hervat een onderbroken download.
4. Modellen en instellingen blijven beschikbaar na afsluiten en opnieuw starten.
5. Kopiëren en opslaan van transcripties werkt.
6. Optionele vertaling werkt en de privacyverklaring beschrijft dat tekst naar een externe vertaaldienst gaat.
7. Updaten vanuit de Store behoudt instellingen en modellen.
8. (1.1) Microfoon: bij audiobron Microfoon of Automatisch wordt de microfoon gevonden en Windows vraagt (indien nodig) toestemming.
9. (1.1) Sneltoetsen werken ook als een ander programma de focus heeft.
10. (1.1) De zwevende balk blijft boven een game in venster/randloos beeld en met "Vergrendelen" gaan klikken erdoorheen.
11. (1.1) Bij een update van een oudere versie blijven de oude instellingen werken (taalnamen worden omgezet naar taalcodes) en verschijnt eenmalig de taalkeuze.

## Bewuste grenzen

- Dit is een eerste verpakkingsbasis, geen bewijs dat de app al Store-gecertificeerd is.
- De Store-identiteit kan pas definitief worden ingevuld nadat Partner Center de app-identiteit heeft aangemaakt.
- De bestaande EXE/Inno Setup-workflow en de standaardbranch worden niet aangepast door deze voorbereidingsbranch.
- De huidige Inno Setup-uninstallactie verwijdert gebruikersdata; die actie geldt niet voor de Store-versie. Bij Store-verwijdering moet de gebruiker data desgewenst zelf kunnen verwijderen, en de Store-versie mag niet proberen gebruikersbestanden buiten zijn eigen appdata zonder duidelijke reden te verwijderen.

## Officiële documentatie

- [Code signing options for Windows app developers](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options)
- [MSIX package requirements](https://learn.microsoft.com/windows/apps/publish/publish-your-app/package-version-numbering)
- [Store readiness checklist](https://learn.microsoft.com/windows/apps/publish/store-readiness-checklist)
- [Upload MSIX app packages](https://learn.microsoft.com/windows/apps/publish/publish-your-app/msix/upload-app-packages)

## Store-afbeeldingen
1. Logo's: `python tools/make_assets.py` (staan al in `packaging/msix/Assets`; het MSIX-script gebruikt ze automatisch). Voor de Store-listing upload je `store-assets/StoreIcon-300x300.png`.
2. Screenshots: `pip install pillow` en dan `python tools/make_screenshots.py` op Windows. Upload de PNG's uit `store-screenshots/nl` en `store-screenshots/en` (min. 1366x768, max. 10 per taal).
