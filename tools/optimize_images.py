#!/usr/bin/env python3
"""Convert blog images (PNG/JPG) to optimized WebP files under assets/<slug>/.

Requires Pillow (`pip install pillow`). build.py itself needs no dependencies;
this helper is only run when adding a new post's images.

Usage:
    python3 tools/optimize_images.py <source_dir> <slug>
    python3 tools/optimize_images.py nm-blog/005-my-topic 005-my-topic \
        --shorts-url https://youtube.com/shorts/XXXXXXXXXXX

Output:
    assets/<slug>/<same-stem>.webp   (max width 1200px, quality 82)
    assets/<slug>/shorts.webp        (9:16 YouTube Shorts cover, width 360px)

Images are shared by every language: content/ko/<slug>.md, content/tr/<slug>.md,
content/bg/<slug>.md and content/ru/<slug>.md all point to assets/<slug>/...
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.exit("Pillow is required: pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def human(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.2f} MB"
    return f"{n / 1024:.1f} KB"


def convert_one(src: Path, dst: Path, max_width: int, quality: int) -> tuple[int, int, tuple[int, int]]:
    before = src.stat().st_size
    with Image.open(src) as im:
        im.load()
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            im = im.convert("RGBA")
        else:
            im = im.convert("RGB")
        if im.width > max_width:
            height = round(im.height * max_width / im.width)
            im = im.resize((max_width, height), Image.LANCZOS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "WEBP", quality=quality, method=6)
        size = im.size
    after = dst.stat().st_size
    return before, after, size


def youtube_id(url: str) -> str | None:
    m = re.search(r"(?:youtube\.com/shorts/|youtu\.be/|youtube\.com/watch\?v=|youtube\.com/live/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def fetch_shorts_cover(video_id: str) -> Image.Image:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FablBlogBuilder/1.0)"}
    for name in ("oar2.jpg", "oar1.jpg", "hqdefault.jpg"):
        url = f"https://i.ytimg.com/vi/{video_id}/{name}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as res:
                data = res.read()
            im = Image.open(io.BytesIO(data))
            im.load()
            return im.convert("RGB")
        except (urllib.error.URLError, OSError):
            continue
    raise RuntimeError(f"Could not download a thumbnail for YouTube video {video_id}")


def save_shorts_cover(url: str, dst: Path, width: int = 360, quality: int = 80) -> tuple[int, tuple[int, int]]:
    vid = youtube_id(url)
    if not vid:
        raise ValueError(f"Not a YouTube URL: {url}")
    im = fetch_shorts_cover(vid)
    if im.width > width:
        height = round(im.height * width / im.width)
        im = im.resize((width, height), Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "WEBP", quality=quality, method=6)
    return dst.stat().st_size, im.size


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source_dir", help="folder holding img-1.png, img-2.png, img-3.png, diagram.png ...")
    ap.add_argument("slug", help="post slug; files go to assets/<slug>/")
    ap.add_argument("--max-width", type=int, default=1200)
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--shorts-url", help="YouTube Shorts URL — saves its 9:16 cover as assets/<slug>/shorts.webp")
    args = ap.parse_args()

    src_dir = Path(args.source_dir)
    if not src_dir.is_absolute():
        src_dir = (ROOT / src_dir).resolve()
    if not src_dir.is_dir():
        sys.exit(f"Source folder not found: {src_dir}")

    out_dir = ASSETS_DIR / args.slug
    sources = sorted(p for p in src_dir.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES and not p.name.startswith("."))
    if not sources:
        sys.exit(f"No images found in {src_dir}")

    total_before = total_after = 0
    for src in sources:
        dst = out_dir / f"{src.stem}.webp"
        before, after, size = convert_one(src, dst, args.max_width, args.quality)
        total_before += before
        total_after += after
        print(f"  {src.name} -> {dst.relative_to(ROOT)}  {size[0]}x{size[1]}  {human(before)} -> {human(after)}")

    if args.shorts_url:
        dst = out_dir / "shorts.webp"
        size, dims = save_shorts_cover(args.shorts_url, dst)
        total_after += size
        print(f"  shorts cover -> {dst.relative_to(ROOT)}  {dims[0]}x{dims[1]}  {human(size)}")

    print(f"Total: {human(total_before)} -> {human(total_after)}  (assets/{args.slug}/)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
