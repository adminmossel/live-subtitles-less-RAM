# Microsoft Store / MSIX-voorbereiding

Deze route is bedoeld voor publicatie van **Live Ondertitels als MSIX** in de Microsoft Store. De bestaande Inno Setup/EXE-release blijft ongewijzigd.

## Status

- [x] Geïsoleerde voorbereidingsbranch aangemaakt: `store-msix-prep`
- [x] MSIX-manifesttemplate toegevoegd
- [x] Buildscript toegevoegd dat de bestaande PyInstaller-map verpakt
- [ ] Partner Center-account en app-reservering afronden
- [ ] De exacte pakketidentiteit invullen vanuit Partner Center
- [ ] Eerste MSIX-build uitvoeren op Windows en valideren
- [ ] Installatie en alle app-functies testen
- [ ] Store-listing, privacyverklaring en certificering afronden

## Wat we uit Partner Center nodig hebben

Open in Partner Center de productidentiteit van de gereserveerde app en noteer exact:

- **Package/Identity Name** → `STORE_PACKAGE_NAME`
- **Publisher** (de volledige DN-string, vaak beginnend met `CN=`) → `STORE_PUBLISHER`
- **Publisher display name** → `STORE_PUBLISHER_DISPLAY_NAME`

Deze waarden zijn geen zelfgekozen namen: ze moeten exact overeenkomen met Partner Center. De Store-reservering moet ook de naam **Live Ondertitels** toestaan.

## Een MSIX bouwen

Op een Windows-pc met Python/build dependencies en de Windows 10/11 SDK:

```powershell
$env:STORE_PACKAGE_NAME = "WAARDE_UIT_PARTNER_CENTER"
$env:STORE_PUBLISHER = "CN=WAARDE_UIT_PARTNER_CENTER"
$env:STORE_PUBLISHER_DISPLAY_NAME = "WEERGAVENAAM_UIT_PARTNER_CENTER"
./packaging/build-msix.ps1 -Version 1.0.0.0
```

Het pakket verschijnt in `dist/msix/`. Het script bouwt eerst de bestaande PyInstaller-app, maakt de MSIX-afbeeldingsbestanden, vult het manifest in en voert MakeAppx-validatie uit.

Het pakket wordt **niet lokaal ondertekend**. Voor een MSIX die via de Microsoft Store wordt ingediend, ondertekent Microsoft het pakket na goedkeuring. Een lokaal zelfondertekend testpakket is een ander scenario en is niet bedoeld voor Store-upload.

## Technische aandachtspunten om te testen

De applicatie is een klassieke Windows-desktopapp (Tkinter/PyInstaller) en gebruikt WASAPI-loopback voor systeemaudio. Daarom declareert het manifest `runFullTrust`. `internetClient` is nodig voor de optionele downloads van spraakmodellen en vertaling.

De volgende zaken moeten op een echte Windows-installatie uit de Store worden gecontroleerd:

1. De app start via het Store Startmenu-item.
2. WASAPI-loopback vindt het standaard afspeelapparaat en ondertitelt pc-audio, ook met oortjes.
3. Modeldownload vanaf Hugging Face werkt en hervat een onderbroken download.
4. Modellen en instellingen blijven beschikbaar na afsluiten en opnieuw starten.
5. Kopiëren en opslaan van transcripties werkt.
6. Optionele vertaling werkt en de privacyverklaring beschrijft dat tekst naar een externe vertaaldienst gaat.
7. Updaten vanuit de Store behoudt instellingen en modellen.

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
