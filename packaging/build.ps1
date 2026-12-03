# Bouwt de geinstalleerde versie (map dist\LiveOndertitels) met PyInstaller.
[CmdletBinding()]
param(
    [switch]$SkipSelfTest
)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

python -m PyInstaller --noconfirm --clean --windowed --name LiveOndertitels --icon icon.ico `
  --add-data "icon.ico;." --add-data "icon.png;." --add-data "THIRD_PARTY_NOTICES.txt;." --add-data "LICENSE;." `
  --exclude-module av --exclude-module onnxruntime --exclude-module huggingface_hub `
  --exclude-module matplotlib --exclude-module scipy --exclude-module pandas --exclude-module IPython `
  --collect-all faster_whisper --collect-all tokenizers `
  app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller is mislukt' }

if (-not $SkipSelfTest) {
    # Zelftest wordt normaal uitgevoerd; MSIX-build kan deze overslaan wanneer Windows
    # het nog niet ondertekende EXE-bestand door toepassingsbeheer blokkeert.
    $p = Start-Process -FilePath "dist\LiveOndertitels\LiveOndertitels.exe" -ArgumentList '--selftest' -Wait -PassThru
    $report = Join-Path $env:APPDATA 'LiveOndertitels\selftest.txt'
    if (Test-Path $report) { Get-Content $report }
    if ($p.ExitCode -ne 0) { throw "Zelftest mislukt (exitcode $($p.ExitCode))" }
    Write-Host 'Bouw en zelftest geslaagd.'
} else {
    Write-Warning 'Zelftest overgeslagen; de app is gebouwd maar nog niet functioneel getest.'
}
