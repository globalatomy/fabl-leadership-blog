#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fabl Leadership Academy — static blog builder (Python standard library only).

Reads Markdown posts from content/<lang>/*.md and writes the complete static
website into docs/ (published by GitHub Pages from the `main` branch /docs).

Usage:
    python3 build.py                       # build docs/ with the production URL
    python3 build.py --base-url URL        # build for another site root
    python3 build.py --serve 8000          # build, then preview at http://localhost:8000/

Adding a post (any language):
    1. Optimize images into assets/<slug>/ (tools/optimize_images.py)
    2. Write content/<lang>/<slug>.md with YAML frontmatter:
         ---
         title: "..."
         date: 2026-12-28
         topic_id: "2-3"
         topic_title: "..."
         slug: "005-my-post"
         summary: "..."
         tags: [태그1, 태그2]
         youtube_shorts_url: "https://youtube.com/shorts/XXXXXXXXXXX"
         lang: ko
         ---
    3. python3 build.py && git add -A && git commit -m "post: ..." && git push
"""
from __future__ import annotations

import argparse
import functools
import html
import json
import re
import shutil
import sys
from datetime import date as _date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CONTENT_DIR = ROOT / "content"
ASSETS_DIR = ROOT / "assets"
STATIC_DIR = ROOT / "static"
OUT_DIR = ROOT / "docs"

DEFAULT_BASE_URL = "https://blog.atomyfabl.com"
DEFAULT_CNAME = "blog.atomyfabl.com"
SITE_NAME = "Fabl Leadership Academy"
DEFAULT_LANG = "ko"
CHARS_PER_MINUTE = 500
LANGS_ALL_ORDER = ["ko", "tr", "bg", "ru"]

BRAND_SVG = (
    '<svg viewBox="0 0 40 40" aria-hidden="true" focusable="false">'
    '<circle cx="20" cy="20" r="20" fill="#16243d"/>'
    '<path d="M13.8 10.2h13.4v3.9h-8.6v4.3h7.1v3.9h-7.1v7.5h-4.8z" fill="#c9a262"/>'
    '<circle cx="30.2" cy="11" r="1.7" fill="#c9a262"/>'
    "</svg>"
)

PLAY_SVG = (
    '<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false">'
    '<circle cx="24" cy="24" r="22" fill="rgba(22,36,61,.58)" stroke="rgba(255,255,255,.9)" stroke-width="2"/>'
    '<path d="M19.5 15.5v17l13.5-8.5-13.5-8.5z" fill="#ffffff"/>'
    "</svg>"
)

LANGS = [
    {
        "code": "ko",
        "label": "한국어",
        "html_lang": "ko",
        "og_locale": "ko_KR",
        "ui": {
            "home_title_plain": "리더십과 네트워크 마케팅, 매일 한 편의 글",
            "home_title_html": '리더십과 네트워크 마케팅,<br><span class="accent">매일 한 편의 글</span>',
            "home_sub": "20인의 글로벌 네트워크 마케팅 리더가 남긴 가르침을 매일 한 편의 글로 정리합니다. 한국어를 시작으로 터키어, 불가리아어, 러시아어로 이어집니다.",
            "all_posts": "모든 글",
            "latest": "최신 글",
            "read": "글 읽기",
            "min_read": "{n}분 읽기",
            "prev": "이전 글",
            "next": "다음 글",
            "back_all": "글 목록으로",
            "shorts_title": "같은 내용을 1분 영상으로 압축했습니다",
            "shorts_cta": "YouTube Shorts로 보기",
            "posts_count": "{n}편의 글",
            "topic": "주제",
            "coming_tag": "준비 중",
            "coming_title": "이 언어의 블로그는 준비 중입니다",
            "coming_body": "곧 이 언어로도 리더십과 네트워크 마케팅 글을 만나 보실 수 있습니다. 글은 추가되는 대로 자동으로 게시됩니다.",
            "coming_back": "한국어 블로그 보기",
            "footer_note": "리더십과 네트워크 마케팅을 매일 한 편의 글로 나눕니다.",
            "home": "홈",
        },
    },
    {
        "code": "tr",
        "label": "Türkçe",
        "html_lang": "tr",
        "og_locale": "tr_TR",
        "ui": {
            "home_title_plain": "Liderlik ve ağ pazarlama üzerine her gün bir yazı",
            "home_title_html": 'Liderlik ve ağ pazarlama üzerine<br><span class="accent">her gün bir yazı</span>',
            "home_sub": "Küresel ağ pazarlama liderlerinin öğretilerini her gün bir yazıyla derliyoruz. Korece ile başladık; Türkçe, Bulgarca ve Rusça ile devam ediyoruz.",
            "all_posts": "Tüm yazılar",
            "latest": "En son yazılar",
            "read": "Yazıyı oku",
            "min_read": "{n} dk okuma",
            "prev": "Önceki yazı",
            "next": "Sonraki yazı",
            "back_all": "Tüm yazılara dön",
            "shorts_title": "Aynı içerik 1 dakikalık videoda",
            "shorts_cta": "YouTube Shorts'ta izle",
            "posts_count": "{n} yazı",
            "topic": "Konu",
            "coming_tag": "Yakında",
            "coming_title": "Türkçe blog çok yakında",
            "coming_body": "Bu bölümde Türkçe liderlik ve ağ pazarlama yazıları çok yakında yayınlanacak. Türkçe yazılar eklendiğinde bu sayfa otomatik olarak güncellenir.",
            "coming_back": "Korece bloga git",
            "footer_note": "Liderlik ve ağ pazarlama üzerine her gün bir yazı.",
            "home": "Ana sayfa",
        },
    },
    {
        "code": "bg",
        "label": "Български",
        "html_lang": "bg",
        "og_locale": "bg_BG",
        "ui": {
            "home_title_plain": "Лидерство и мрежов маркетинг — по една статия всеки ден",
            "home_title_html": 'Лидерство и мрежов маркетинг —<br><span class="accent">по една статия всеки ден</span>',
            "home_sub": "Събираме уроците на глобалните лидери в мрежовия маркетинг в една статия на ден. Започнахме на корейски; продължаваме на турски, български и руски.",
            "all_posts": "Всички статии",
            "latest": "Последни статии",
            "read": "Прочетете статията",
            "min_read": "{n} мин четене",
            "prev": "Предишна статия",
            "next": "Следваща статия",
            "back_all": "Обратно към всички статии",
            "shorts_title": "Същото съдържание в 1-минутно видео",
            "shorts_cta": "Гледайте в YouTube Shorts",
            "posts_count": "{n} статии",
            "topic": "Тема",
            "coming_tag": "Очаквайте скоро",
            "coming_title": "Българският блог идва скоро",
            "coming_body": "Тук съвсем скоро ще се появят статии за лидерство и мрежов маркетинг на български език. Когато бъдат добавени, тази страница ще се обнови автоматично.",
            "coming_back": "Към корейския блог",
            "footer_note": "Лидерство и мрежов маркетинг — по една статия на ден.",
            "home": "Начало",
        },
    },
    {
        "code": "ru",
        "label": "Русский",
        "html_lang": "ru",
        "og_locale": "ru_RU",
        "ui": {
            "home_title_plain": "Лидерство и сетевой маркетинг — по одной статье каждый день",
            "home_title_html": 'Лидерство и сетевой маркетинг —<br><span class="accent">по одной статье каждый день</span>',
            "home_sub": "Собираем уроки мировых лидеров сетевого маркетинга в одну статью в день. Начали с корейского; продолжаем на турецком, болгарском и русском.",
            "all_posts": "Все статьи",
            "latest": "Последние статьи",
            "read": "Читать статью",
            "min_read": "{n} мин чтения",
            "prev": "Предыдущая статья",
            "next": "Следующая статья",
            "back_all": "Ко всем статьям",
            "shorts_title": "То же содержание в минутном видео",
            "shorts_cta": "Смотреть в YouTube Shorts",
            "posts_count": "{n} статей",
            "topic": "Тема",
            "coming_tag": "Скоро",
            "coming_title": "Русский блог скоро появится",
            "coming_body": "Здесь скоро появятся статьи о лидерстве и сетевом маркетинге на русском языке. Когда они будут добавлены, эта страница обновится автоматически.",
            "coming_back": "Открыть корейский блог",
            "footer_note": "Лидерство и сетевой маркетинг — по одной статье в день.",
            "home": "Главная",
        },
    },
]
LANG_BY_CODE = {cfg["code"]: cfg for cfg in LANGS}


# --------------------------------------------------------------------------
# Frontmatter
# --------------------------------------------------------------------------
def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        inner = value[1:-1]
        if value[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    return value


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse a small YAML subset: key: value, key: [a, b], key: with '- item' lists."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end = idx
            break
    if end is None:
        return {}, text

    meta: dict = {}
    current_key = None
    for raw in lines[1:end]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_key:
            meta.setdefault(current_key, [])
            if isinstance(meta[current_key], str):
                meta[current_key] = [meta[current_key]] if meta[current_key] else []
            meta[current_key].append(_unquote(stripped[2:]))
            continue
        if ":" not in raw:
            continue
        key, value = raw.split(":", 1)
        key = key.strip()
        value = value.strip()
        current_key = key
        if value == "":
            meta[key] = []
        elif value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            meta[key] = [_unquote(item) for item in inner.split(",") if item.strip()] if inner else []
        else:
            meta[key] = _unquote(value)
    return meta, "\n".join(lines[end + 1 :])


# --------------------------------------------------------------------------
# Minimal self-contained Markdown renderer (headings, lists, tables, quotes,
# images, links, bold/italic, inline code, horizontal rules, hashtag chips)
# --------------------------------------------------------------------------
IMAGE_MD_RE = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)')
LINK_MD_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
IMG_TAG_LINE_RE = re.compile(r"^\[IMG:\s*([^\]]+)\]\s*$")
IMAGE_ONLY_RE = re.compile(r'^!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)\s*$')
HR_RE = re.compile(r"^([-*_])(?:\s*\1){2,}$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
UL_RE = re.compile(r"^\s*[-*+]\s+(.*)$")
OL_RE = re.compile(r"^\s*(\d+)[.)]\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")
HASHTAGS_RE = re.compile(r"^(#[^\s#]+)(\s+#[^\s#]+)*$")


class ImageNotFound(FileNotFoundError):
    pass


def resolve_img(src: str, ctx: dict) -> str:
    """Resolve an image reference inside a post to a docs-relative URL."""
    src = html.unescape(src.strip())
    if re.match(r"^(https?:)?//", src) or src.startswith("/") or src.startswith("data:"):
        return src
    src = src.lstrip("./")
    slug = ctx["slug"]
    if src.startswith("assets/"):
        candidate = ROOT / src
        rel = src
    else:
        name = src.split("/")[-1]
        candidate = ASSETS_DIR / slug / name
        rel = f"assets/{slug}/{name}"
    if not candidate.exists():
        # tolerate older .png references when a .webp sibling exists
        alt = ASSETS_DIR / slug / f"{Path(src).stem}.webp"
        if not src.startswith("assets/") and alt.exists():
            candidate = alt
            rel = f"assets/{slug}/{alt.name}"
        else:
            raise ImageNotFound(f"Image not found: {candidate} (post: {slug})")
    return f"{ctx['root']}/{rel}"


def _stash(tokens: list, fragment: str) -> str:
    tokens.append(fragment)
    return f"\x00{len(tokens) - 1}\x00"


def render_inline(text: str, ctx: dict) -> str:
    tokens: list[str] = []
    s = html.escape(text, quote=False)

    # inline code
    s = re.sub(r"`([^`\n]+)`", lambda m: _stash(tokens, f"<code>{m.group(1)}</code>"), s)

    # markdown images
    def _img(m: re.Match) -> str:
        alt, src, title = m.group(1), m.group(2), m.group(3)
        t = f' title="{html.escape(title)}"' if title else ""
        return _stash(
            tokens,
            f'<img src="{html.escape(resolve_img(src, ctx), quote=True)}" '
            f'alt="{html.escape(alt)}" loading="lazy"{t}>',
        )

    s = IMAGE_MD_RE.sub(_img, s)

    # markdown links
    def _link(m: re.Match) -> str:
        href = html.escape(m.group(2), quote=True)
        return _stash(
            tokens,
            f'<a href="{href}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>',
        )

    s = LINK_MD_RE.sub(_link, s)

    # bare URLs
    def _url(m: re.Match) -> str:
        raw = m.group(0)
        trail = ""
        while raw and raw[-1] in ".,;:!?)":
            trail = raw[-1] + trail
            raw = raw[:-1]
        if not raw:
            return m.group(0)
        href = html.escape(raw, quote=True)
        return _stash(
            tokens,
            f'<a href="{href}" target="_blank" rel="noopener noreferrer">{raw}</a>',
        ) + trail

    s = re.sub(r'https?://[^\s<>"\x00]+', _url, s)

    # bold then italic
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\*\w])\*([^\*\n]+)\*(?!\*)", r"<em>\1</em>", s)

    for i, fragment in enumerate(tokens):
        s = s.replace(f"\x00{i}\x00", fragment)
    return s


def _is_block_start(lines: list[str], i: int) -> bool:
    stripped = lines[i].strip()
    if not stripped:
        return True
    if stripped.startswith("```"):
        return True
    if re.match(r"^#{1,6}\s", stripped):
        return True
    if HR_RE.match(stripped):
        return True
    if IMG_TAG_LINE_RE.match(stripped) or IMAGE_ONLY_RE.match(stripped):
        return True
    if stripped.startswith(">"):
        return True
    if UL_RE.match(lines[i]) or OL_RE.match(lines[i]):
        return True
    if "|" in stripped and i + 1 < len(lines) and TABLE_SEP_RE.match(lines[i + 1]):
        return True
    return False


def _split_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def _parse_table(lines: list[str], i: int, ctx: dict) -> tuple[str, int]:
    header = _split_row(lines[i])
    seps = _split_row(lines[i + 1])
    aligns = []
    for sep in seps:
        sep = sep.strip()
        if sep.startswith(":") and sep.endswith(":"):
            aligns.append("center")
        elif sep.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    i += 2
    body_rows = []
    while i < len(lines) and lines[i].strip() and "|" in lines[i]:
        body_rows.append(_split_row(lines[i]))
        i += 1

    def _align(idx: int) -> str:
        a = aligns[idx] if idx < len(aligns) else "left"
        return "" if a == "left" else f' style="text-align:{a}"'

    out = ['<div class="table-wrap"><table>', "<thead><tr>"]
    for idx, cell in enumerate(header):
        out.append(f"<th{_align(idx)}>{render_inline(cell, ctx)}</th>")
    out.append("</tr></thead>")
    if body_rows:
        out.append("<tbody>")
        for row in body_rows:
            out.append("<tr>")
            for idx in range(len(header)):
                cell = row[idx] if idx < len(row) else ""
                out.append(f"<td{_align(idx)}>{render_inline(cell, ctx)}</td>")
            out.append("</tr>")
        out.append("</tbody>")
    out.append("</table></div>")
    return "".join(out), i


def _parse_list(lines: list[str], i: int, ctx: dict) -> tuple[str, int]:
    ordered = bool(OL_RE.match(lines[i])) and not UL_RE.match(lines[i])
    items: list[list[str]] = []
    n = len(lines)
    while i < n:
        line = lines[i]
        m = OL_RE.match(line) if ordered else UL_RE.match(line)
        if m:
            items.append([m.group(m.lastindex) if ordered else m.group(1)])
            i += 1
            continue
        if not line.strip():
            # a blank line ends the list unless the next line continues it
            if i + 1 < n and ((OL_RE.match(lines[i + 1]) if ordered else UL_RE.match(lines[i + 1]))):
                i += 1
                continue
            break
        if items and (line.startswith("  ") or line.startswith("\t")):
            items[-1].append(line.strip())
            i += 1
            continue
        break

    tag = "ol" if ordered else "ul"
    out = [f"<{tag}>"]
    for item in items:
        out.append(f"<li>{render_inline(' '.join(item), ctx)}</li>")
    out.append(f"</{tag}>")
    return "".join(out), i


def render_markdown(md: str, ctx: dict) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        stripped = raw.strip()
        if not stripped:
            i += 1
            continue

        # fenced code block
        if stripped.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(buf))}</code></pre>")
            continue

        # horizontal rule
        if HR_RE.match(stripped):
            out.append("<hr>")
            i += 1
            continue

        # heading
        m = HEADING_RE.match(stripped)
        if m:
            level = len(m.group(1))
            out.append(f"<h{level}>{render_inline(m.group(2), ctx)}</h{level}>")
            i += 1
            continue

        # [IMG: file] line
        m = IMG_TAG_LINE_RE.match(stripped)
        if m:
            src = resolve_img(m.group(1).strip(), ctx)
            out.append(f'<figure><img src="{html.escape(src, quote=True)}" alt="" loading="lazy"></figure>')
            i += 1
            continue

        # ![alt](src) line on its own -> figure
        m = IMAGE_ONLY_RE.match(stripped)
        if m:
            alt, src, title = m.group(1), m.group(2), m.group(3)
            t = f' title="{html.escape(title)}"' if title else ""
            resolved = resolve_img(src, ctx)
            out.append(
                f'<figure><img src="{html.escape(resolved, quote=True)}" '
                f'alt="{html.escape(alt)}" loading="lazy"{t}></figure>'
            )
            i += 1
            continue

        # blockquote
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner = render_markdown("\n".join(buf), ctx)
            out.append(f"<blockquote>{inner}</blockquote>")
            continue

        # table
        if "|" in stripped and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]):
            table_html, i = _parse_table(lines, i, ctx)
            out.append(table_html)
            continue

        # list
        if UL_RE.match(raw) or OL_RE.match(raw):
            list_html, i = _parse_list(lines, i, ctx)
            out.append(list_html)
            continue

        # paragraph
        buf = [stripped]
        i += 1
        while i < n and lines[i].strip() and not _is_block_start(lines, i):
            buf.append(lines[i].strip())
            i += 1
        para = " ".join(buf)

        # tag label ("🏷️ 태그")
        if para.startswith("🏷"):
            out.append(f'<p class="tag-label">{html.escape(para)}</p>')
            continue
        # hashtag chips paragraph
        if HASHTAGS_RE.match(para):
            chips = "".join(f'<span class="tag">{html.escape(tok)}</span>' for tok in para.split())
            out.append(f'<p class="hashtags">{chips}</p>')
            continue
        out.append(f"<p>{render_inline(para, ctx)}</p>")

    return "\n".join(out)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def format_date(date_str: str, lang: str, long: bool = False) -> str:
    try:
        y, m, d = (int(x) for x in date_str.split("-"))
    except ValueError:
        return date_str
    if lang == "ko":
        return f"{y}년 {m}월 {d}일" if long else f"{y}. {m}. {d}."
    return f"{d:02d}.{m:02d}.{y}"


def compute_reading_minutes(body: str) -> int:
    text = re.sub(r"```.*?```", "", body, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[IMG:[^\]]*\]", "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[#>*`|\-\[\]()]", " ", text)
    chars = len(re.sub(r"\s+", "", text))
    return max(1, int(round(chars / CHARS_PER_MINUTE)))


def extract_video_id(url: str) -> str | None:
    if not url:
        return None
    m = re.search(
        r"(?:youtube\.com/shorts/|youtu\.be/|youtube\.com/watch\?v=|youtube\.com/live/)([A-Za-z0-9_-]{11})",
        url,
    )
    return m.group(1) if m else None


def strip_first_h1(body: str) -> str:
    lines = body.lstrip("\n").split("\n")
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        if re.match(r"^#\s+", line):
            return "\n".join(lines[idx + 1 :]).lstrip("\n")
        break
    return body


def pick_thumbnail(slug: str) -> str | None:
    folder = ASSETS_DIR / slug
    if not folder.is_dir():
        return None
    for name in ("img-1.webp", "img-1.png", "img-1.jpg"):
        if (folder / name).exists():
            return f"assets/{slug}/{name}"
    for candidate in sorted(folder.iterdir()):
        if candidate.suffix.lower() in {".webp", ".png", ".jpg", ".jpeg"} and candidate.name != "shorts.webp":
            return f"assets/{slug}/{candidate.name}"
    return None


# --------------------------------------------------------------------------
# Content loading
# --------------------------------------------------------------------------
def load_posts() -> tuple[dict[str, list[dict]], list[str]]:
    warnings: list[str] = []
    posts_by_lang: dict[str, list[dict]] = {code: [] for code in LANGS_ALL_ORDER}
    for code in LANGS_ALL_ORDER:
        folder = CONTENT_DIR / code
        if not folder.is_dir():
            continue
        seen: set[str] = set()
        for path in sorted(folder.glob("*.md")):
            if path.name.lower() in {"readme.md", "index.md"}:
                continue
            meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            if meta.get("lang") and meta["lang"] != code:
                warnings.append(f"{path.name}: frontmatter lang={meta['lang']} differs from folder {code}; using folder.")
            slug = str(meta.get("slug") or path.stem).strip()
            title = str(meta.get("title") or "").strip()
            if not title:
                m = re.search(r"^#\s+(.+)$", body, flags=re.M)
                title = m.group(1).strip() if m else slug
                warnings.append(f"{path.name}: missing title in frontmatter; using heading.")
            date_str = str(meta.get("date") or "").strip()
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
                raise SystemExit(f"{path}: frontmatter 'date' must be YYYY-MM-DD (got {date_str!r})")
            if slug in seen:
                raise SystemExit(f"Duplicate slug '{slug}' in content/{code}/")
            seen.add(slug)
            tags = meta.get("tags") or []
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",") if t.strip()]
            tags = [str(t).lstrip("#") for t in tags]
            shorts_url = str(meta.get("youtube_shorts_url") or "").strip()
            post = {
                "lang": code,
                "slug": slug,
                "title": title,
                "date": date_str,
                "topic_id": str(meta.get("topic_id") or "").strip(),
                "topic_title": str(meta.get("topic_title") or "").strip(),
                "summary": str(meta.get("summary") or "").strip(),
                "tags": tags,
                "youtube_shorts_url": shorts_url,
                "video_id": extract_video_id(shorts_url),
                "body": body.strip() + "\n",
                "minutes": compute_reading_minutes(body),
                "thumb": pick_thumbnail(slug),
                "source": path.name,
            }
            if not post["summary"]:
                # fallback: first paragraph of body
                first_p = next((ln.strip() for ln in body.split("\n") if ln.strip() and not ln.strip().startswith(("#", ">", "!", "|", "-"))), "")
                post["summary"] = re.sub(r"[*`]", "", first_p)[:160]
            posts_by_lang[code].append(post)
        posts_by_lang[code].sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts_by_lang, warnings


# --------------------------------------------------------------------------
# HTML fragments
# --------------------------------------------------------------------------
def render_lang_nav(posts_by_lang: dict[str, list[dict]], current_code: str, root: str, slug: str | None = None) -> str:
    links = []
    for cfg in LANGS:
        code = cfg["code"]
        langs_posts = posts_by_lang.get(code, [])
        empty = len(langs_posts) == 0
        if slug and any(p["slug"] == slug for p in langs_posts):
            href = f"{root}/{code}/{slug}/"
        else:
            href = f"{root}/{code}/"
        classes = ["lang-link"]
        if code == current_code:
            classes.append("is-active")
        if empty:
            classes.append("is-empty")
        current = ' aria-current="page"' if code == current_code else ""
        title = ' title="준비 중 (Coming soon)"' if empty and code != current_code else ""
        links.append(
            f'<a class="{" ".join(classes)}" href="{href}" hreflang="{code}" lang="{code}"{current}{title}>'
            f"{html.escape(cfg['label'])}</a>"
        )
    return f'<nav class="lang-nav" aria-label="Language">{"".join(links)}</nav>'


def render_header(lang_code: str, root: str, posts_by_lang: dict, slug: str | None = None) -> str:
    lang_home = f"{root}/{lang_code}/"
    return (
        '<header class="site-header">'
        '<div class="header-inner">'
        f'<a class="brand" href="{lang_home}" aria-label="{SITE_NAME} — {lang_code}">'
        f'<span class="brand-mark">{BRAND_SVG}</span>'
        '<span class="brand-text">'
        f'<span class="brand-name">{SITE_NAME}</span>'
        '<span class="brand-tag">Leadership · Network Marketing · Blog</span>'
        "</span>"
        "</a>"
        f"{render_lang_nav(posts_by_lang, lang_code, root, slug)}"
        "</div>"
        "</header>"
    )


def render_footer(lang_code: str, root: str, posts_by_lang: dict) -> str:
    ui = LANG_BY_CODE[lang_code]["ui"]
    links = []
    for cfg in LANGS:
        code = cfg["code"]
        current = ' aria-current="page"' if code == lang_code else ""
        links.append(
            f'<a href="{root}/{code}/" hreflang="{code}" lang="{code}"{current}>{html.escape(cfg["label"])}</a>'
        )
    year = _date.today().year
    return (
        '<footer class="site-footer">'
        '<div class="footer-inner">'
        f'<div class="footer-brand">{SITE_NAME}</div>'
        f'<p class="footer-note">{html.escape(ui["footer_note"])}</p>'
        f'<nav class="footer-langs" aria-label="Language">{"".join(links)}</nav>'
        f'<p class="footer-copy">© {year} {SITE_NAME}</p>'
        "</div>"
        "</footer>"
    )


def render_shell(
    *,
    lang_code: str,
    root: str,
    posts_by_lang: dict,
    current_slug: str | None,
    title: str,
    description: str,
    canonical: str,
    og_type: str,
    og_image: str | None,
    body_html: str,
    extra_head: str = "",
) -> str:
    cfg = LANG_BY_CODE[lang_code]
    esc_title = html.escape(title, quote=True)
    esc_desc = html.escape(description, quote=True)
    og_tags = ""
    if og_image:
        og_tags = (
            f'<meta property="og:image" content="{html.escape(og_image, quote=True)}">\n'
            f'<meta name="twitter:image" content="{html.escape(og_image, quote=True)}">\n'
        )
    canonical_esc = html.escape(canonical, quote=True)
    return f"""<!doctype html>
<html lang="{cfg["html_lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc_title}</title>
<meta name="description" content="{esc_desc}">
<link rel="canonical" href="{canonical_esc}">
<meta name="theme-color" content="#16243d">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="{cfg["og_locale"]}">
<meta property="og:title" content="{esc_title}">
<meta property="og:description" content="{esc_desc}">
<meta property="og:url" content="{canonical_esc}">
{og_tags}<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc_title}">
<meta name="twitter:description" content="{esc_desc}">
<link rel="icon" href="{root}/assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{root}/assets/style.css">
{extra_head}</head>
<body>
{render_header(lang_code, root, posts_by_lang, slug=current_slug)}
{body_html}
{render_footer(lang_code, root, posts_by_lang)}
</body>
</html>
"""


def json_ld_script(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{payload}</script>\n'


# --------------------------------------------------------------------------
# Page builders
# --------------------------------------------------------------------------
def render_card(post: dict, root: str, default_thumb: str | None) -> str:
    ui = LANG_BY_CODE[post["lang"]]["ui"]
    thumb = post["thumb"] or default_thumb
    thumb_html = ""
    if thumb:
        thumb_html = (
            '<div class="card-thumb">'
            f'<img src="{root}/{html.escape(thumb, quote=True)}" alt="" loading="lazy" width="1200" height="675">'
            "</div>"
        )
    topic = post["topic_id"]
    topic_text = f'{ui["topic"]} {topic}' if topic else ""
    if topic_text and post.get("topic_title"):
        topic_text = f"{topic_text} · {post['topic_title']}"
    chip_html = f'<span class="chip-topic">{html.escape(topic_text)}</span>' if topic_text else ""
    tags_html = " ".join(f"#{html.escape(t)}" for t in post["tags"][:3])
    return (
        '<article class="post-card">'
        f'<a class="card-inner" href="{post["slug"]}/">'
        f"{thumb_html}"
        '<div class="card-body">'
        f'<div class="card-meta">{chip_html}<time datetime="{post["date"]}">{format_date(post["date"], post["lang"])}</time></div>'
        f'<h3 class="card-title">{html.escape(post["title"])}</h3>'
        f'<p class="card-summary">{html.escape(post["summary"])}</p>'
        '<div class="card-foot">'
        f'<span class="card-tags">{tags_html}</span>'
        f'<span class="card-read">{html.escape(ui["min_read"].format(n=post["minutes"]))} <span class="arrow" aria-hidden="true">→</span></span>'
        "</div>"
        "</div>"
        "</a>"
        "</article>"
    )


def build_lang_home(cfg: dict, posts: list[dict], posts_by_lang: dict, base_url: str, default_og: str | None) -> str:
    code = cfg["code"]
    ui = cfg["ui"]
    root = ".."
    canonical = f"{base_url}/{code}/"
    latest_date = posts[0]["date"] if posts else None

    if not posts:
        body = f"""<main id="content">
  <section class="coming-soon">
    <div class="coming-inner">
      <p class="eyebrow">Fabl Leadership Academy · Blog</p>
      <span class="chip-soon">{html.escape(ui["coming_tag"])}</span>
      <h1 class="coming-title">{html.escape(ui["coming_title"])}</h1>
      <p class="coming-body">{html.escape(ui["coming_body"])}</p>
      <a class="btn-primary" href="{root}/{DEFAULT_LANG}/"><span aria-hidden="true">←</span>&nbsp;{html.escape(ui["coming_back"])}</a>
    </div>
  </section>
</main>"""
        ld = {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": ui["coming_title"],
            "url": canonical,
            "inLanguage": code,
        }
        extra = json_ld_script(ld)
        title = f'{ui["coming_title"]} — {SITE_NAME}'
        return render_shell(
            lang_code=code,
            root=root,
            posts_by_lang=posts_by_lang,
            current_slug=None,
            title=title,
            description=ui["coming_body"],
            canonical=canonical,
            og_type="website",
            og_image=default_og,
            body_html=body,
            extra_head=extra,
        )

    cards = "\n".join(render_card(p, root, None) for p in posts)
    count_text = ui["posts_count"].format(n=len(posts))
    body = f"""<main id="content">
  <section class="hero">
    <div class="hero-inner">
      <p class="eyebrow">Fabl Leadership Academy · Blog</p>
      <h1 class="hero-title">{ui["home_title_html"]}</h1>
      <p class="hero-lede">{html.escape(ui["home_sub"])}</p>
      <div class="hero-meta">
        <span class="hero-pill">{html.escape(cfg["label"])}</span>
        <span>{html.escape(count_text)}</span>
      </div>
    </div>
  </section>
  <section class="posts" aria-label="{html.escape(ui['latest'])}">
    <div class="section-head">
      <h2>{html.escape(ui["latest"])}</h2>
      <span class="section-count">{html.escape(count_text)}</span>
    </div>
    <div class="card-grid">
{cards}
    </div>
  </section>
</main>"""
    ld = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": f"{SITE_NAME} — {cfg['label']}",
        "url": canonical,
        "inLanguage": code,
        "description": ui["home_sub"],
        "blogPost": [
            {
                "@type": "BlogPosting",
                "headline": p["title"],
                "url": f"{base_url}/{code}/{p['slug']}/",
                "datePublished": p["date"],
            }
            for p in posts
        ],
    }
    extra = json_ld_script(ld)
    if latest_date:
        extra = f'<meta name="last-modified" content="{latest_date}">\n' + extra
    title = f'{SITE_NAME} — {ui["home_title_plain"]}'
    return render_shell(
        lang_code=code,
        root=root,
        posts_by_lang=posts_by_lang,
        current_slug=None,
        title=title,
        description=ui["home_sub"],
        canonical=canonical,
        og_type="website",
        og_image=default_og,
        body_html=body,
        extra_head=extra,
    )


def build_post_page(post: dict, posts: list[dict], posts_by_lang: dict, base_url: str) -> str:
    code = post["lang"]
    ui = LANG_BY_CODE[code]["ui"]
    root = "../.."
    canonical = f"{base_url}/{code}/{post['slug']}/"

    body_md = strip_first_h1(post["body"])
    md_html = render_markdown(body_md, {"slug": post["slug"], "root": root})

    topic_text = f'{ui["topic"]} {post["topic_id"]}'.strip()
    if post.get("topic_title"):
        topic_text = f'{topic_text} · {post["topic_title"]}' if post["topic_id"] else post["topic_title"]
    chip_html = f'<span class="chip-topic">{html.escape(topic_text)}</span>' if topic_text else ""

    # prev (older) / next (newer); posts are sorted newest-first
    idx = next(i for i, p in enumerate(posts) if p["slug"] == post["slug"])
    older = posts[idx + 1] if idx + 1 < len(posts) else None
    newer = posts[idx - 1] if idx - 1 >= 0 else None

    def nav_card(target: dict | None, label: str, cls: str) -> str:
        if not target:
            return '<span class="nav-placeholder" aria-hidden="true"></span>'
        arrow = "←" if cls == "nav-prev" else "→"
        label_html = f'{arrow} {html.escape(label)}' if cls == "nav-prev" else f'{html.escape(label)} {arrow}'
        return (
            f'<a class="nav-card {cls}" href="{root}/{code}/{target["slug"]}/">'
            f'<span class="nav-label">{label_html}</span>'
            f'<span class="nav-title">{html.escape(target["title"])}</span>'
            "</a>"
        )

    post_nav = (
        '<nav class="post-nav" aria-label="Posts">'
        f'{nav_card(older, ui["prev"], "nav-prev")}'
        f'{nav_card(newer, ui["next"], "nav-next")}'
        "</nav>"
    )

    shorts_html = ""
    if post["video_id"]:
        cover_rel = f"assets/{post['slug']}/shorts.webp"
        cover_url = f"{root}/{cover_rel}" if (ROOT / cover_rel).exists() else f"https://i.ytimg.com/vi/{post['video_id']}/oar2.jpg"
        shorts_html = f"""<aside class="shorts-card" aria-label="YouTube Shorts">
  <a class="shorts-link" href="{html.escape(post['youtube_shorts_url'], quote=True)}" target="_blank" rel="noopener noreferrer">
    <span class="shorts-thumb">
      <img src="{html.escape(cover_url, quote=True)}" alt="" loading="lazy" width="360" height="640">
      <span class="shorts-play">{PLAY_SVG}</span>
    </span>
    <span class="shorts-text">
      <span class="shorts-eyebrow">YouTube Shorts · 1 min</span>
      <span class="shorts-title">{html.escape(ui["shorts_title"])}</span>
      <span class="shorts-cta">{html.escape(ui["shorts_cta"])} <span aria-hidden="true">↗</span></span>
    </span>
  </a>
</aside>"""

    body = f"""<main id="content">
  <div class="post-wrap">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="{root}/{code}/"><span aria-hidden="true">←</span>&nbsp;{html.escape(ui["all_posts"])}</a>
    </nav>
    <article class="post">
      <header class="post-header">
        {chip_html}
        <h1 class="post-title">{html.escape(post["title"])}</h1>
        <div class="post-meta">
          <time datetime="{post["date"]}">{format_date(post["date"], code, long=True)}</time>
          <span class="dot" aria-hidden="true">·</span>
          <span>{html.escape(ui["min_read"].format(n=post["minutes"]))}</span>
        </div>
        <div class="post-ornament" aria-hidden="true"><span></span></div>
      </header>
      <div class="post-body prose">
{md_html}
      </div>
      {shorts_html}
    </article>
    {post_nav}
    <div class="back-row">
      <a class="btn-ghost" href="{root}/{code}/"><span aria-hidden="true">←</span>&nbsp;{html.escape(ui["back_all"])}</a>
    </div>
  </div>
</main>"""

    og_image = f"{base_url}/{post['thumb']}" if post["thumb"] else None
    if not og_image and post["video_id"]:
        og_image = f"https://i.ytimg.com/vi/{post['video_id']}/oar2.jpg"

    ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post["title"],
        "description": post["summary"],
        "datePublished": post["date"],
        "dateModified": post["date"],
        "inLanguage": code,
        "url": canonical,
        "mainEntityOfPage": canonical,
        "author": {"@type": "Organization", "name": SITE_NAME},
        "publisher": {"@type": "Organization", "name": SITE_NAME},
    }
    if post["tags"]:
        ld["keywords"] = ", ".join(post["tags"])
    if og_image:
        ld["image"] = [og_image]

    extra = json_ld_script(ld)
    if post["youtube_shorts_url"]:
        extra += f'<link rel="related" href="{html.escape(post["youtube_shorts_url"], quote=True)}">\n'
    title = f'{post["title"]} — {SITE_NAME}'
    return render_shell(
        lang_code=code,
        root=root,
        posts_by_lang=posts_by_lang,
        current_slug=post["slug"],
        title=title,
        description=post["summary"],
        canonical=canonical,
        og_type="article",
        og_image=og_image,
        body_html=body,
        extra_head=extra,
    )


def build_root_redirect(base_url: str, default_og: str | None) -> str:
    canonical = f"{base_url}/{DEFAULT_LANG}/"
    og_image = f'<meta property="og:image" content="{html.escape(default_og, quote=True)}">' if default_og else ""
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{SITE_NAME} — 리더십과 네트워크 마케팅 다국어 블로그</title>
<meta name="description" content="Fabl Leadership Academy — 리더십과 네트워크 마케팅을 매일 한 편의 글로 전하는 다국어 블로그 (한국어 · Türkçe · Български · Русский)">
<link rel="canonical" href="{html.escape(canonical, quote=True)}">
<meta http-equiv="refresh" content="0; url=ko/">
<meta name="robots" content="noindex">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{SITE_NAME}">
<meta property="og:description" content="리더십과 네트워크 마케팅, 매일 한 편의 글">
{og_image}
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<main class="redirect-page">
  <p class="redirect-brand">{SITE_NAME}</p>
  <p class="redirect-note">한국어 블로그로 이동합니다…</p>
  <p><a class="btn-primary" href="ko/">한국어 블로그 보기 <span aria-hidden="true">→</span></a></p>
</main>
</body>
</html>
"""


def build_404(base_url: str) -> str:
    path_prefix = urlparse(base_url).path.rstrip("/")
    lang_home = f"{path_prefix}/{DEFAULT_LANG}/"
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>페이지를 찾을 수 없습니다 — {SITE_NAME}</title>
<meta name="robots" content="noindex">
<link rel="icon" href="{path_prefix}/assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{path_prefix}/assets/style.css">
</head>
<body>
<main id="content">
  <section class="coming-soon">
    <div class="coming-inner">
      <p class="eyebrow">Fabl Leadership Academy · Blog</p>
      <span class="chip-soon">404</span>
      <h1 class="coming-title">페이지를 찾을 수 없습니다</h1>
      <p class="coming-body">주소가 바뀌었거나, 아직 준비 중인 페이지입니다. 아래 버튼으로 블로그의 첫 화면으로 돌아가 보세요.</p>
      <a class="btn-primary" href="{lang_home}"><span aria-hidden="true">←</span>&nbsp;블로그 홈으로</a>
    </div>
  </section>
</main>
</body>
</html>
"""


def build_sitemap(posts_by_lang: dict[str, list[dict]], base_url: str) -> str:
    rows = []
    for cfg in LANGS:
        code = cfg["code"]
        posts = posts_by_lang.get(code, [])
        latest = posts[0]["date"] if posts else None
        rows.append((f"{base_url}/{code}/", latest, "daily" if posts else "monthly", "0.9" if posts else "0.3"))
        for p in posts:
            rows.append((f"{base_url}/{code}/{p['slug']}/", p["date"], "monthly", "0.8"))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, freq, prio in rows:
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(loc, quote=True)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append(f"    <changefreq>{freq}</changefreq>")
        lines.append(f"    <priority>{prio}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_robots(base_url: str) -> str:
    return f"User-agent: *\nAllow: /\n\nSitemap: {base_url}/sitemap.xml\n"


def build_posts_json(posts_by_lang: dict[str, list[dict]], base_url: str) -> str:
    """Machine-readable feed of every published post for other web apps.

    Served at <base_url>/posts.json. All post URLs and image URLs are absolute.
    """
    all_posts = [p for code in LANGS_ALL_ORDER for p in posts_by_lang.get(code, [])]
    all_posts.sort(key=lambda p: (p["date"], p["lang"], p["slug"]), reverse=True)
    items = []
    for p in all_posts:
        items.append(
            {
                "title": p["title"],
                "lang": p["lang"],
                "date": p["date"],
                "topic_id": p["topic_id"],
                "topic_title": p["topic_title"],
                "slug": p["slug"],
                "url": f"{base_url}/{p['lang']}/{p['slug']}/",
                "summary": p["summary"],
                "tags": p["tags"],
                "image": f"{base_url}/{p['thumb']}" if p["thumb"] else None,
                "youtube_shorts_url": p["youtube_shorts_url"],
                "reading_minutes": p["minutes"],
            }
        )
    payload = {
        "site": SITE_NAME,
        "base_url": base_url,
        "generated": _date.today().isoformat(),
        "count": len(items),
        "posts": items,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------
LINK_ATTR_RE = re.compile(r'(?:href|src)="([^"]+)"')


def verify_output(base_url: str) -> tuple[int, int, list[str]]:
    pages = 0
    links = 0
    broken: list[str] = []
    base_path = urlparse(base_url).path.rstrip("/")  # e.g. /fabl-leadership-blog
    for html_path in sorted(OUT_DIR.rglob("*.html")):
        pages += 1
        text = html_path.read_text(encoding="utf-8")
        # ignore JSON-LD script content (it has urls in json, no href/src attrs)
        for m in LINK_ATTR_RE.finditer(text):
            target = html.unescape(m.group(1))
            if not target or target.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")):
                continue
            links += 1
            clean = target.split("#")[0].split("?")[0]
            if not clean:
                continue
            if clean.startswith("/"):
                # site-absolute path: strip the Pages project prefix (e.g. /fabl-leadership-blog)
                if base_path and (clean == base_path or clean.startswith(base_path + "/")):
                    clean = clean[len(base_path):] or "/"
                fallback = OUT_DIR / clean.lstrip("/")
            else:
                fallback = (html_path.parent / clean).resolve()
            if clean.endswith("/") or fallback.is_dir():
                if not (fallback / "index.html").exists():
                    broken.append(f"{html_path.relative_to(OUT_DIR)} -> {target} (missing index.html)")
            elif not fallback.exists():
                broken.append(f"{html_path.relative_to(OUT_DIR)} -> {target} (missing file)")
    return pages, links, broken


# --------------------------------------------------------------------------
# Main build
# --------------------------------------------------------------------------
def build(base_url: str, cname: str = DEFAULT_CNAME) -> None:
    base_url = base_url.rstrip("/")
    posts_by_lang, warnings = load_posts()
    for w in warnings:
        print(f"  warning: {w}")

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    # static assets (shared images + css + favicon)
    if ASSETS_DIR.is_dir():
        shutil.copytree(ASSETS_DIR, OUT_DIR / "assets")
    (OUT_DIR / "assets").mkdir(exist_ok=True)
    for static_file in sorted(STATIC_DIR.iterdir()):
        if static_file.is_file():
            shutil.copy2(static_file, OUT_DIR / "assets" / static_file.name)

    # default social image = first post image of the default language
    default_og = None
    for p in posts_by_lang.get(DEFAULT_LANG, []) + [p for ps in posts_by_lang.values() for p in ps]:
        if p["thumb"]:
            default_og = f"{base_url}/{p['thumb']}"
            break

    total_posts = 0
    for cfg in LANGS:
        code = cfg["code"]
        posts = posts_by_lang.get(code, [])
        total_posts += len(posts)
        lang_dir = OUT_DIR / code
        lang_dir.mkdir(parents=True, exist_ok=True)
        (lang_dir / "index.html").write_text(
            build_lang_home(cfg, posts, posts_by_lang, base_url, default_og), encoding="utf-8"
        )
        for post in posts:
            post_dir = lang_dir / post["slug"]
            post_dir.mkdir(parents=True, exist_ok=True)
            page = build_post_page(post, posts, posts_by_lang, base_url)
            (post_dir / "index.html").write_text(page, encoding="utf-8")
            print(f"  built {code}/{post['slug']}/  ({post['minutes']} min, {len(post['tags'])} tags)")

    (OUT_DIR / "index.html").write_text(build_root_redirect(base_url, default_og), encoding="utf-8")
    (OUT_DIR / "404.html").write_text(build_404(base_url), encoding="utf-8")
    (OUT_DIR / "sitemap.xml").write_text(build_sitemap(posts_by_lang, base_url), encoding="utf-8")
    (OUT_DIR / "robots.txt").write_text(build_robots(base_url), encoding="utf-8")
    (OUT_DIR / "posts.json").write_text(build_posts_json(posts_by_lang, base_url), encoding="utf-8")
    # GitHub Pages custom domain (Cloudflare CNAME blog -> globalatomy.github.io)
    if cname:
        (OUT_DIR / "CNAME").write_text(cname + "\n", encoding="utf-8")
    (OUT_DIR / ".nojekyll").write_text("", encoding="utf-8")

    pages, links, broken = verify_output(base_url)
    print(f"Built {total_posts} posts across {len(LANGS)} languages -> {OUT_DIR.relative_to(ROOT)}/")
    print(f"Verified {pages} pages, {links} local links/images: {len(broken)} broken")
    if broken:
        for b in broken:
            print(f"  BROKEN: {b}")
        raise SystemExit("Build finished with broken links.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the Fabl Leadership Academy static blog into docs/.")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL, help=f"site root URL (default: {DEFAULT_BASE_URL})")
    ap.add_argument("--cname", default=DEFAULT_CNAME, help=f"GitHub Pages custom domain written to docs/CNAME (default: {DEFAULT_CNAME}; empty to skip)")
    ap.add_argument("--serve", type=int, metavar="PORT", help="serve docs/ locally after building")
    args = ap.parse_args()
    build(args.base_url, args.cname)

    if args.serve:
        import http.server
        import socketserver

        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT_DIR))
        socketserver.TCPServer.allow_reuse_address = True
        with socketserver.TCPServer(("", args.serve), handler) as httpd:
            print(f"Serving docs/ at http://localhost:{args.serve}/  (Ctrl+C to stop)")
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
