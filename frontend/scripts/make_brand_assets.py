"""Leitet die Cohors-Markenassets aus dem Original-Logo ab (Original bleibt unverändert).

Aufruf (Pillow + numpy + optional imageio-ffmpeg):
    python scripts/make_brand_assets.py <cohors-logo-aeskulap.png> <cohors-logo-animation.mp4> <out-dir> [<copy-dir>]
"""
from __future__ import annotations

import base64
import io
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

NAVY = (0x13, 0x22, 0x4A)
WHITE = (0xFF, 0xFF, 0xFF)


def emblem(logo: Image.Image) -> Image.Image:
    """Schneidet das Achteck-Emblem (ohne Wortmarke) aus und macht Weiß/Halo transparent."""
    a = np.asarray(logo.convert("RGBA")).astype(np.float32)
    alpha = a[..., 3]
    rows = np.where((alpha > 40).any(axis=1))[0]
    # Wortmarke beginnt nach der ersten größeren Leerzeile unterhalb des Emblems.
    occupied = (alpha > 40).sum(axis=1)
    top = rows.min()
    gap = next(i for i in range(top + 200, a.shape[0]) if occupied[i] < 5)
    sub = a[top:gap]
    cols = np.where((sub[..., 3] > 40).any(axis=0))[0]
    sub = sub[:, cols.min() : cols.max() + 1]
    # Hellen Füll-/Halo-Anteil (nahezu weiß) transparent machen, dunkle/orange Pixel behalten.
    rgb = sub[..., :3]
    whiteness = rgb.min(axis=2)  # 255 = weiß
    keep = np.clip((235 - whiteness) / 60.0, 0, 1)
    sub[..., 3] = sub[..., 3] * keep
    img = Image.fromarray(sub.astype(np.uint8), "RGBA")
    # Quadratisch mit etwas Rand
    side = int(max(img.size) * 1.06)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2), img)
    return sq


def light_variant(icon: Image.Image) -> Image.Image:
    """Navy-Anteile auf Weiß umfärben (für dunkle Hintergründe), Orange bleibt."""
    a = np.asarray(icon).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    navy_like = (b > r + 10) & (r < 120)
    a[navy_like, 0:3] = WHITE
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def png_b64(img: Image.Image, size: int) -> str:
    buf = io.BytesIO()
    img.resize((size, size), Image.LANCZOS).save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def header_svg(icon: Image.Image, text_color: str, badge: str | None = None) -> str:
    h = 64
    data = png_b64(icon, 128)
    bg = f'<rect width="248" height="{h}" rx="12" fill="{badge}"/>' if badge else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="248" height="{h}" viewBox="0 0 248 {h}" role="img" aria-label="Cohors">'
        f"{bg}"
        f'<image x="6" y="4" width="56" height="56" href="data:image/png;base64,{data}" xlink:href="data:image/png;base64,{data}"/>'
        f'<text x="72" y="43" font-family="Segoe UI, Helvetica Neue, Arial, sans-serif" font-size="32" '
        f'font-weight="700" letter-spacing="0.5" fill="{text_color}">Cohors</text></svg>'
    )


def main() -> None:
    src, anim, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    copy_dir = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    out.mkdir(parents=True, exist_ok=True)
    logo = Image.open(src)
    shutil.copyfile(src, out / "cohors-logo-full.png")

    icon = emblem(logo)
    icon.resize((256, 256), Image.LANCZOS).save(out / "cohors-icon.png", optimize=True)
    icon.resize((512, 512), Image.LANCZOS).save(out / "cohors-icon-512.png", optimize=True)
    for name, size in (("favicon-32.png", 32), ("favicon-192.png", 192), ("apple-touch-icon-180.png", 180)):
        canvas = Image.new("RGBA", (size, size), (255, 255, 255, 0 if size == 32 else 255))
        pad = 0 if size == 32 else int(size * 0.08)
        ic = icon.resize((size - 2 * pad, size - 2 * pad), Image.LANCZOS)
        canvas.paste(ic, (pad, pad), ic)
        (canvas.convert("RGB") if size == 180 else canvas).save(out / name, optimize=True)

    light = light_variant(icon)
    light.resize((256, 256), Image.LANCZOS).save(out / "cohors-icon-dark.png", optimize=True)
    (out / "cohors-header.svg").write_text(header_svg(icon, "#13224A"), encoding="utf-8")
    (out / "cohors-header-dark.svg").write_text(header_svg(light, "#FFFFFF"), encoding="utf-8")
    (out / "cohors-header-dark-badge.svg").write_text(header_svg(light, "#FFFFFF", badge="#13224A"), encoding="utf-8")

    shutil.copyfile(anim, out / "cohors-logo-animation.mp4")
    try:
        import imageio_ffmpeg

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-i", str(anim), "-an", "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "36",
             "-vf", "scale='min(720,iw)':-2", str(out / "cohors-logo-animation.webm")],
            check=True,
        )
    except Exception as exc:  # noqa: BLE001
        print("WebM-Konvertierung übersprungen:", exc)

    if copy_dir:
        copy_dir.mkdir(parents=True, exist_ok=True)
        for f in out.iterdir():
            shutil.copyfile(f, copy_dir / f.name)
    for f in sorted(out.iterdir()):
        print(f.name, f.stat().st_size)


if __name__ == "__main__":
    main()
