# GitHub Pages website

Deze map bevat uitsluitend de openbare website van Live Subtitles.

## Publiceren
Stel in GitHub bij **Settings → Pages** de bron in op:
- Deploy from a branch
- Branch: `website-github-pages`
- Folder: `/docs`

Sla op. GitHub Pages publiceert daarna `docs/index.html`.

## Los van de Windows-app
De MSIX-build gebruikt de PyInstaller-uitvoer uit `dist/LiveOndertitels` en neemt deze map `docs/` niet mee. De websitebestanden veranderen de Windows-app of het Store-pakket dus niet.
