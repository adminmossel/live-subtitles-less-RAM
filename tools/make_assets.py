"""Maakt alle logo-formaten voor de Microsoft Store, het MSIX-pakket, de taakbalk en de app uit icon.png.

Het ontwerp wordt NIET aangepast: alleen verkleind/vergroot (Lanczos, met correcte transparantie) en verliesvrij gecomprimeerd.
Elke gecomprimeerde PNG wordt gecontroleerd: de pixels moeten identiek zijn aan de niet-gecomprimeerde versie.

Gebruik:  python tools/make_assets.py [--source icon.png]
Hoe scherper de bron, hoe scherper het resultaat: de huidige bron is 256x256, dus formaten boven 256 px zijn vergroot.
Heb je het origineel (bijvoorbeeld 1024x1024 of een vector), geef dat dan mee met --source en draai het opnieuw."""
import argparse
import io
from pathlib import Path

from PIL import Image

try:
    import oxipng
except ImportError:
    oxipng = None

ROOT = Path(__file__).resolve().parent.parent
SCALES = (100, 125, 150, 200, 400)
BASES = {'Square44x44Logo': 44, 'Square150x150Logo': 150, 'StoreLogo': 50}
TARGETS = (16, 24, 32, 48, 256)                       # taakbalk, Start, titelbalk, Verkenner
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def resize(im, n):
    """Schalen met premultiplied alpha, zodat er geen donkere randjes ontstaan langs de transparante hoeken."""
    if im.width == n and im.height == n: return im.copy()
    return im.convert('RGBa').resize((n, n), Image.LANCZOS).convert('RGBA')


def png_bytes(im):
    buf = io.BytesIO(); im.save(buf, 'PNG', optimize=True); data = buf.getvalue()
    if oxipng:
        try:
            better = oxipng.optimize_from_memory(data, level=6)
            same = list(Image.open(io.BytesIO(better)).convert('RGBA').getdata()) == list(im.convert('RGBA').getdata())
            if same and len(better) < len(data): data = better
        except Exception: pass
    return data


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--source', default=str(ROOT / 'icon.png'))
    ap.add_argument('--out', default=str(ROOT / 'packaging' / 'msix' / 'Assets')); ap.add_argument('--store', default=str(ROOT / 'store-assets'))
    a = ap.parse_args()
    src = Image.open(a.source).convert('RGBA'); out, store = Path(a.out), Path(a.store)
    out.mkdir(parents=True, exist_ok=True); store.mkdir(parents=True, exist_ok=True)
    made, upscaled = [], []
    def save(path, n, folder=out):
        data = png_bytes(resize(src, n)); (folder / path).write_bytes(data); made.append((path, n, len(data)))
        if n > src.width: upscaled.append(path)
    for name, base in BASES.items():
        save(f'{name}.png', base)                                         # vaste naam die het manifest gebruikt
        for sc in SCALES: save(f'{name}.scale-{sc}.png', round(base * sc / 100))
    for n in TARGETS:
        for suffix in ('', '_altform-unplated', '_altform-lightunplated'):
            save(f'Square44x44Logo.targetsize-{n}{suffix}.png', n)
    save('StoreIcon-300x300.png', 300, store)                              # Partner Center: app-icoon (1:1)
    ico = src if src.width >= 256 else src.resize((256, 256), Image.LANCZOS)
    ico_path = ROOT / 'icon.ico'
    frames = [resize(ico, n) for n in ICO_SIZES]
    frames[-1].save(ico_path, format='ICO', sizes=[(n, n) for n in ICO_SIZES], append_images=frames[:-1])
    if a.source == str(ROOT / 'icon.png'):
        data = png_bytes(src); (ROOT / 'icon.png').write_bytes(data)           # zelfde pixels, kleiner bestand
    print(f'{len(made)} PNG-bestanden gemaakt in {out} en {store}; icon.ico met {len(ICO_SIZES)} formaten.')
    print('Verliesvrije optimizer:', 'oxipng' if oxipng else 'alleen Pillow (installeer "pyoxipng" voor extra compressie)')
    if upscaled: print(f'Let op: {len(upscaled)} bestanden zijn groter dan de bron ({src.width}px) en dus vergroot, bijvoorbeeld {upscaled[0]}. Gebruik --source met een grotere bron voor maximale scherpte.')


if __name__ == '__main__': main()
