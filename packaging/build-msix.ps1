# Build a Microsoft Store MSIX package from the existing PyInstaller application.
# PackageName and Publisher must match the Product identity in Partner Center exactly.
[CmdletBinding()]
param(
    [string]$Version = "1.0.0.0",
    [string]$PackageName = $(if ($env:STORE_PACKAGE_NAME) { $env:STORE_PACKAGE_NAME } else { "Adminmossel.LiveSubtitleswindows" }),
    [string]$Publisher = $(if ($env:STORE_PUBLISHER) { $env:STORE_PUBLISHER } else { "CN=7A03EAC1-C9E9-403E-BCAE-F99A17FBF897" }),
    [string]$PublisherDisplayName = $(if ($env:STORE_PUBLISHER_DISPLAY_NAME) { $env:STORE_PUBLISHER_DISPLAY_NAME } else { "Adminmossel" }),
    [switch]$SkipAppBuild
)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not $PackageName -or -not $Publisher -or -not $PublisherDisplayName) {
    throw "Vul STORE_PACKAGE_NAME, STORE_PUBLISHER en STORE_PUBLISHER_DISPLAY_NAME in met de exacte waarden uit Partner Center."
}
if ($Version -notmatch '^\d+\.\d+\.\d+\.\d+$') {
    throw "MSIX-versie moet uit vier getallen bestaan, bijvoorbeeld 1.0.0.0."
}
if ($PackageName -match '__|[<>"]' -or $Publisher -match '__|[<>"]' -or $PublisherDisplayName -match '__|[<>"]') {
    throw "De Partner Center-identiteitswaarden bevatten ongeldige placeholder- of XML-tekens."
}

if (-not $SkipAppBuild) {
    # Windows Smart App Control/application control may block the unsigned EXE self-test.
    # Build the files, but defer execution testing until a trusted Store-signed package is available.
    & "$PSScriptRoot\build.ps1" -SkipSelfTest
    if ($LASTEXITCODE -ne 0) { throw "De bestaande PyInstaller-build is mislukt." }
}

$source = Join-Path (Get-Location) 'dist\LiveOndertitels'
$manifestTemplate = Join-Path $PSScriptRoot 'msix\AppxManifest.xml.template'
if (-not (Test-Path (Join-Path $source 'LiveOndertitels.exe'))) {
    throw "De PyInstaller-app ontbreekt: $source. Voer eerst packaging/build.ps1 uit."
}

$stage = Join-Path (Get-Location) 'dist\msix-staging'
$outDir = Join-Path (Get-Location) 'dist\msix'
$outFile = Join-Path $outDir "LiveOndertitels-$Version.msix"
Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
New-Item $stage -ItemType Directory -Force | Out-Null
New-Item (Join-Path $stage 'Assets') -ItemType Directory -Force | Out-Null
New-Item $outDir -ItemType Directory -Force | Out-Null
Copy-Item (Join-Path $source '*') $stage -Recurse -Force

# Voorbereide, geoptimaliseerde logo-formaten (alle schalen en taakbalkformaten, zie tools\make_assets.py).
$prebuiltAssets = Join-Path $PSScriptRoot 'msix\Assets'
if (Test-Path (Join-Path $prebuiltAssets 'StoreLogo.png')) {
    Copy-Item (Join-Path $prebuiltAssets '*.png') (Join-Path $stage 'Assets') -Force
} else {
# Create the exact image dimensions required by the package manifest from the app icon.
Add-Type -AssemblyName System.Drawing
$iconPath = Join-Path (Get-Location) 'icon.png'
if (-not (Test-Path $iconPath)) { throw "Bronicoon niet gevonden: $iconPath" }
$sourceImage = [System.Drawing.Image]::FromFile($iconPath)
try {
    foreach ($asset in @(
        @{ Name = 'StoreLogo.png'; Size = 50 },
        @{ Name = 'Square150x150Logo.png'; Size = 150 },
        @{ Name = 'Square44x44Logo.png'; Size = 44 }
    )) {
        $bitmap = New-Object System.Drawing.Bitmap($asset.Size, $asset.Size)
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
            try {
                $graphics.Clear([System.Drawing.Color]::FromArgb(20, 20, 31))
                $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
                $graphics.DrawImage($sourceImage, 0, 0, $asset.Size, $asset.Size)
            } finally { $graphics.Dispose() }
            $bitmap.Save((Join-Path $stage "Assets\$($asset.Name)"), [System.Drawing.Imaging.ImageFormat]::Png)
        } finally { $bitmap.Dispose() }
    }
} finally { $sourceImage.Dispose() }
}

$manifest = Get-Content $manifestTemplate -Raw
$replacements = @{
    '__PACKAGE_NAME__' = $PackageName
    '__PUBLISHER__' = $Publisher
    '__PUBLISHER_DISPLAY_NAME__' = $PublisherDisplayName
    '__VERSION__' = $Version
}
foreach ($key in $replacements.Keys) { $manifest = $manifest.Replace($key, [System.Security.SecurityElement]::Escape($replacements[$key])) }
if ($manifest -match '__[A-Z_]+__') { throw "Niet alle manifest-placeholders zijn ingevuld." }
Set-Content (Join-Path $stage 'AppxManifest.xml') $manifest -Encoding utf8

$makeAppx = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeAppx) { throw "MakeAppx.exe niet gevonden. Installeer de Windows 10/11 SDK." }

& $makeAppx.FullName pack /d $stage /p $outFile /o
if ($LASTEXITCODE -ne 0) { throw "MakeAppx kon het MSIX-pakket niet maken." }
# MakeAppx in current Windows SDKs has no "validate" verb. Validate the package by unpacking it.
$validationDir = Join-Path (Get-Location) 'dist\msix-validation'
Remove-Item $validationDir -Recurse -Force -ErrorAction SilentlyContinue
& $makeAppx.FullName unpack /p $outFile /d $validationDir
if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $validationDir 'AppxManifest.xml'))) {
    throw "MSIX-controle is mislukt: het pakket kon niet correct worden uitgepakt."
}
Remove-Item $validationDir -Recurse -Force

Write-Host "MSIX gemaakt: $outFile"
Write-Host "Dit pakket is bewust niet lokaal ondertekend; Microsoft ondertekent het na Store-certificering."
