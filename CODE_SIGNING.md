# Code signing policy

> Dit document is vereist door de SignPath Foundation voor gratis ondertekening van open-sourceprojecten.
> Vul de gemarkeerde stukken in voordat je de aanvraag indient.

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

## Rollen
- **Eigenaar, auteur en goedkeurder:** <JOUW NAAM> (@<JOUW GITHUB-NAAM>). Alle ondertekeningsverzoeken worden handmatig goedgekeurd.
- Iedereen met toegang tot de repository of tot SignPath gebruikt tweestapsverificatie (MFA).

## Hoe een ondertekende versie ontstaat
1. Een release start door een tag `v*` te pushen.
2. GitHub Actions bouwt het installatieprogramma op een schone Windows-runner uit de publieke broncode.
3. De bouw wordt ingediend bij SignPath; de eigenaar keurt het verzoek goed.
4. Pas daarna wordt het ondertekende installatieprogramma gepubliceerd bij GitHub Releases.

## Wat wordt ondertekend
Alleen binaire bestanden die uit de broncode van dit project worden gebouwd (het programma en het installatieprogramma).
Onderdelen van derden behouden hun eigen handtekening of blijven onondertekend (zie THIRD_PARTY_NOTICES.txt).

## Privacy
Zie PRIVACY.md. De app verzamelt geen gegevens en maakt alleen verbinding met het internet om spraakmodellen te downloaden en, als je dat aanzet, tekst te vertalen.
