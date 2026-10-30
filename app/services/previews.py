from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageOps

CACHE_ROOT = Path("./cache/thumbnails").resolve()
CACHE_ROOT.mkdir(parents=True, exist_ok=True)

def thumbnail_for(asset_id: int, source_path: str, size: int = 720) -> Path:
    src = Path(source_path)
    out = CACHE_ROOT / f"{asset_id}.jpg"
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (size, size), (17, 22, 27))
        x = (size - im.width) // 2
        y = (size - im.height) // 2
        canvas.paste(im, (x, y))
        canvas.save(out, "JPEG", quality=86, optimize=True)
    return out
