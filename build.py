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
from urllib.parse import urlparse, quote

ROOT = Path(__file__).resolve().parent
CONTENT_DIR = ROOT / "content"
ASSETS_DIR = ROOT / "assets"
STATIC_DIR = ROOT / "static"
OUT_DIR = ROOT / "docs"

DEFAULT_BASE_URL = "https://blog.atomyfabl.com"
DEFAULT_CNAME = "blog.atomyfabl.com"
GOOGLE_SITE_VERIFICATION = "pXF4BMY9BMAyszlHmHOIACXwTd10WQUaED848-9hEM4"
GOOGLE_VERIFY_META = f'<meta name="google-site-verification" content="{GOOGLE_SITE_VERIFICATION}">' 
GA4_MEASUREMENT_ID = "G-MKGH91NMG3"
ADSENSE_CLIENT = "ca-pub-2593360757733558"
# Manual AdSense ad units created in the atomytr01@gmail.com account for blog.atomyfabl.com
ADSENSE_SLOT_TOP = "4248408056"    # blog-top-display (Display, responsive)
ADSENSE_SLOT_MID = "9917123976"    # blog-mid-inarticle (In-article, fluid)
ADSENSE_SLOT_BOTTOM = "1872837791" # blog-bottom-display (Display, responsive)


def render_ad_unit(slot: str, kind: str = "display", extra_class: str = "") -> str:
    """A manual AdSense unit wrapped in a .ad-slot container (script is in <head>)."""
    if kind == "in-article":
        ins = (
            '<ins class="adsbygoogle"\n'
            '     style="display:block; text-align:center;"\n'
            '     data-ad-layout="in-article"\n'
            '     data-ad-format="fluid"\n'
            f'     data-ad-client="{ADSENSE_CLIENT}"\n'
            f'     data-ad-slot="{slot}"></ins>'
        )
    else:
        ins = (
            '<ins class="adsbygoogle"\n'
            '     style="display:block"\n'
            f'     data-ad-client="{ADSENSE_CLIENT}"\n'
            f'     data-ad-slot="{slot}"\n'
            '     data-ad-format="auto"\n'
            '     data-full-width-responsive="true"></ins>'
        )
    cls = f"ad-slot {extra_class}".strip()
    return (
        f'<div class="{cls}">\n'
        f'{ins}\n'
        '<script>(adsbygoogle = window.adsbygoogle || []).push({});</script>\n'
        '</div>'
    )


def inject_adsense_units(md_html: str) -> str:
    """Insert the top and mid manual ad units into a rendered post body.

    Top: right below the hero diagram that follows the intro (or before the
    first <h2>). Mid: right before the interior <h2> closest to the middle of
    the content; skipped on very short posts with fewer than 3 <h2> sections.
    """
    h2_pos = [m.start() for m in re.finditer(r'<h2[\s>]', md_html)]

    # --- top ad: below the hero diagram / intro, before the first section heading
    ad_top = render_ad_unit(ADSENSE_SLOT_TOP, extra_class="ad-slot-top")
    if h2_pos:
        first_h2 = h2_pos[0]
        figures = [m.end() for m in re.finditer(r'</figure>', md_html[:first_h2])]
        insert_at = figures[-1] if figures else first_h2
    else:
        p_end = md_html.find('</p>')
        insert_at = p_end + 4 if p_end >= 0 else 0
    md_html = md_html[:insert_at] + f'\n{ad_top}\n' + md_html[insert_at:]

    # --- mid ad: before the <h2> closest to 50% of the article body
    h2_pos = [m.start() for m in re.finditer(r'<h2[\s>]', md_html)]
    if len(h2_pos) >= 3:
        inner = h2_pos[1:-1]  # never the first (intro) or last (wrap-up) section
        target = len(md_html) * 0.5
        best = min(inner, key=lambda i: (abs(i - target), i))
        ad_mid = render_ad_unit(ADSENSE_SLOT_MID, kind="in-article", extra_class="ad-slot-mid")
        md_html = md_html[:best] + f'{ad_mid}\n' + md_html[best:]

    return md_html


def render_adsense_head() -> str:
    """Google AdSense auto-ads — injected once into <head> of every generated page."""
    return (
        f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_CLIENT}" crossorigin="anonymous"></script>\n'
    )


def render_ga4_head() -> str:
    """Google tag (gtag.js) — GA4, injected into <head> of every generated page."""
    gid = GA4_MEASUREMENT_ID
    return (
        "<!-- Google tag (gtag.js) -->\n"
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script>\n'
        "<script>\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        "  function gtag(){dataLayer.push(arguments);}\n"
        "  gtag('js', new Date());\n"
        f"  gtag('config', '{gid}');\n"
        "</script>\n"
    )
SITE_NAME = "Fabl Leadership Academy"
DEFAULT_LANG = "ko"
CHARS_PER_MINUTE = 500
CHARS_PER_MINUTE_BY_LANG = {
    "ko": 500, "tr": 1000, "de": 1000, "bg": 950, "ru": 950, "ky": 950,
    "ar": 900, "fa": 900, "th": 900, "en": 1000,
}
LANGS_ALL_ORDER = ["ko", "tr", "bg", "ru", "de", "ar", "th", "fa", "ky", "en"]
GOOGLE_FONTS_URL = (
    "https://fonts.googleapis.com/css2?"
    "family=Noto+Sans+KR:wght@400;500;700;900&"
    "family=Noto+Sans+Arabic:wght@400;500;700;900&"
    "family=Noto+Sans+Thai:wght@400;500;700;900&"
    "family=Noto+Sans:wght@400;500;700;900&"
    "family=Vazirmatn:wght@400;500;700;900&"
    "display=swap"
)

# --------------------------------------------------------------------------
# Push notifications (PWA) — placeholder, disabled by default.
# Nothing is rendered while enabled is False (no fake "알림 켜기" button).
# When the user connects a OneSignal App ID, set enabled=True and fill in
# onesignal_app_id below; build.py then injects the OneSignal Web SDK into
# every page's <head>. The PWA manifest and icons are already served.
# --------------------------------------------------------------------------
PUSH_CONFIG = {
    "enabled": True,
    "onesignal_app_id": "73522bc6-e5a1-4612-a5b6-67835d6e8145",
    "safari_web_id": "web.onesignal.auto.5c44608d-852e-4e28-9501-302895454737",
    "site_name": "Fabl Leadership Academy",
    "default_title": "Fabl Leadership Academy",
    "default_body": "새 글이 올라오면 알려 드릴게요.",
}

# Localized labels for the custom push pill + iOS "add to Home Screen" helper.
PUSH_I18N = {
    "ko": {"off": "알림 받기", "on": "알림 켜짐", "hint": "공유(□↑) → 홈 화면에 추가 후 앱으로 열어 알림을 허용하세요"},
    "tr": {"off": "Bildirimleri Aç", "on": "Bildirimler açık", "hint": "Paylaş (□↑) → Ana Ekrana Ekle, sonra uygulama olarak açıp bildirimlere izin verin"},
    "bg": {"off": "Известия", "on": "Известията са включени", "hint": "Сподели (□↑) → Добави към началния екран, после отворете като приложение и разрешете известията"},
    "ru": {"off": "Уведомления", "on": "Уведомления включены", "hint": "Поделиться (□↑) → На экран «Домой», затем откройте как приложение и разрешите уведомления"},
    "de": {"off": "Benachrichtigungen", "on": "Benachrichtigungen aktiv", "hint": "Teilen (□↑) → Zum Home-Bildschirm, dann als App öffnen und Benachrichtigungen erlauben"},
    "ar": {"off": "تفعيل الإشعارات", "on": "الإشعارات مفعّلة", "hint": "مشاركة (□↑) → إضافة إلى الشاشة الرئيسية، ثم افتحه كتطبيق واسمح بالإشعارات"},
    "th": {"off": "รับการแจ้งเตือน", "on": "เปิดการแจ้งเตือนแล้ว", "hint": "แชร์ (□↑) → เพิ่มไปที่หน้าจอโฮม แล้วเปิดผ่านแอปและอนุญาตการแจ้งเตือน"},
    "fa": {"off": "فعال‌سازی اعلان", "on": "اعلان‌ها فعال است", "hint": "اشتراک‌گذاری (□↑) → افزودن به صفحهٔ اصلی، سپس از طریق برنامه باز کنید و اعلان‌ها را مجاز کنید"},
    "ky": {"off": "Билдирмелер", "on": "Билдирмелер күйгүзүлдү", "hint": "Бөлүшүү (□↑) → Башкы экранга кошуу, андан соң колдонмо катары ачып, билдирмелерге уруксат бериңиз"},
    "en": {"off": "Get notifications", "on": "Notifications on", "hint": "Share (□↑) → Add to Home Screen, then open as an app and allow notifications"},
}

# Share bar (bottom of every post) — labels in all 9 languages.
SHARE_I18N = {
    "ko": {"title": "이 글 공유하기", "copy": "링크 복사", "copied": "복사됨!", "share": "공유하기"},
    "tr": {"title": "Bu yazıyı paylaş", "copy": "Bağlantıyı kopyala", "copied": "Kopyalandı!", "share": "Paylaş"},
    "bg": {"title": "Сподели статията", "copy": "Копирай връзката", "copied": "Копирано!", "share": "Сподели"},
    "ru": {"title": "Поделиться статьёй", "copy": "Скопировать ссылку", "copied": "Скопировано!", "share": "Поделиться"},
    "de": {"title": "Beitrag teilen", "copy": "Link kopieren", "copied": "Kopiert!", "share": "Teilen"},
    "ar": {"title": "شارك هذا المقال", "copy": "نسخ الرابط", "copied": "تم النسخ!", "share": "مشاركة"},
    "th": {"title": "แชร์บทความนี้", "copy": "คัดลอกลิงก์", "copied": "คัดลอกแล้ว!", "share": "แชร์"},
    "fa": {"title": "اشتراک‌گذاری این مطلب", "copy": "کپی پیوند", "copied": "کپی شد!", "share": "اشتراک‌گذاری"},
    "ky": {"title": "Бул макаланы бөлүшүү", "copy": "Шилтемени көчүрүү", "copied": "Көчүрүлдү!", "share": "Бөлүшүү"},
    "en": {"title": "Share this post", "copy": "Copy link", "copied": "Copied!", "share": "Share"},
}

SHARE_ICONS = {
    "whatsapp": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M12.04 2a9.9 9.9 0 0 0-8.5 14.96L2 22l5.16-1.5A9.9 9.9 0 1 0 12.04 2zm0 18.06a8.1 8.1 0 0 1-4.14-1.13l-.3-.18-3.06.89.9-2.98-.2-.31a8.12 8.12 0 1 1 6.8 3.7zm4.46-6.07c-.24-.12-1.44-.71-1.66-.79-.22-.08-.38-.12-.55.12-.16.24-.63.79-.77.95-.14.16-.28.18-.52.06-.24-.12-1.03-.38-1.96-1.21-.72-.65-1.21-1.44-1.35-1.68-.14-.24-.02-.37.1-.49.11-.11.24-.28.36-.42.12-.14.16-.24.24-.4.08-.16.04-.3-.02-.42-.06-.12-.55-1.32-.75-1.81-.2-.48-.4-.42-.55-.42h-.47c-.16 0-.42.06-.64.3-.22.24-.84.82-.84 2s.86 2.32.98 2.48c.12.16 1.7 2.6 4.12 3.64.58.25 1.03.4 1.38.51.58.18 1.11.16 1.53.1.47-.07 1.44-.59 1.64-1.16.2-.57.2-1.06.14-1.16-.06-.1-.22-.16-.46-.28z"/>'
        "</svg>"
    ),
    "viber": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M12 2C6.9 2 2.8 5.6 2.8 10.1c0 2.5 1.3 4.7 3.4 6.2v3.9l3.2-2.1c.8.2 1.7.4 2.6.4 5.1 0 9.2-3.6 9.2-8.1S17.1 2 12 2zm-1.3 4.6c.3 0 .6.2.7.5l.7 1.7c.1.3 0 .6-.2.8l-.5.5c.9 1.6 2.2 2.9 3.8 3.8l.5-.5c.2-.2.5-.3.8-.2l1.7.7c.3.1.5.4.5.7 0 1.4-1.1 2.5-2.5 2.5-4.2 0-7.6-3.4-7.6-7.6 0-1.4 1.1-2.5 2.5-2.5z"/>'
        "</svg>"
    ),
    "facebook": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M22 12a10 10 0 1 0-11.56 9.88v-6.99H7.9V12h2.54V9.8c0-2.5 1.49-3.89 3.77-3.89 1.09 0 2.24.2 2.24.2v2.46h-1.26c-1.24 0-1.63.77-1.63 1.56V12h2.78l-.45 2.89h-2.33v6.99A10 10 0 0 0 22 12z"/>'
        "</svg>"
    ),
    "telegram": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">'
        '<path d="M21.6 4.3 2.9 11.5c-1 .4-1 1.3 0 1.7l4.6 1.4 1.8 5.6c.2.7.4.9 1.1.9.5 0 .8-.2 1.2-.5l2.5-2.4 4.9 3.6c.9.5 1.5.2 1.7-.8l3.1-14.6c.3-1.2-.5-1.7-1.2-1.4zM8.9 14.1l9.2-5.8c.4-.2.8-.1.5.2l-7.6 6.9-.3 3.3-1.8-4.6z"/>'
        "</svg>"
    ),
    "copy": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        '<rect x="9" y="9" width="11" height="11" rx="2.2"/><path d="M5 15V5.5A2.5 2.5 0 0 1 7.5 3H17"/>'
        "</svg>"
    ),
    "share": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        '<path d="M12 15V4"/><path d="m8 7.5 4-4 4 4"/><path d="M5 12v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/>'
        "</svg>"
    ),
}

BELL_SVG = (
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M12 3.5a1.2 1.2 0 0 1 1.2 1.2v.7a5.6 5.6 0 0 1 4.4 5.5v3.1l1.4 2.1a.8.8 0 0 1-.7 1.2H5.7a.8.8 0 0 1-.7-1.2l1.4-2.1v-3.1a5.6 5.6 0 0 1 4.4-5.5v-.7A1.2 1.2 0 0 1 12 3.5z" '
    'fill="currentColor"/>'
    '<path d="M10 19.2a2.2 2.2 0 0 0 4 0z" fill="currentColor"/>'
    "</svg>"
)

UI_LCL = {
    "ko": "ko-KR", "tr": "tr-TR", "bg": "bg-BG", "ru": "ru-RU", "de": "de-DE",
    "ar": "ar", "th": "th-TH", "fa": "fa-IR", "ky": "ky-KG", "en": "en",
}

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
        "dir": "ltr",
        "og_locale": "ko_KR",
        "ui": {
            "home_title_plain": "리더십과 네트워크 마케팅, 매일 한 편의 글",
            "home_title_html": '리더십과 네트워크 마케팅,<br><span class="accent">매일 한 편의 글</span>',
            "home_sub": "20인의 글로벌 네트워크 마케팅 리더가 남긴 가르침을 매일 한 편의 글로 정리합니다. 한국어, 터키어, 불가리아어, 러시아어, 독일어, 아랍어, 태국어, 페르시아어, 키르기스어, 영어 10개 언어로 이어집니다.",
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
        "dir": "ltr",
        "og_locale": "tr_TR",
        "ui": {
            "home_title_plain": "Liderlik ve ağ pazarlama üzerine her gün bir yazı",
            "home_title_html": 'Liderlik ve ağ pazarlama üzerine<br><span class="accent">her gün bir yazı</span>',
            "home_sub": "Küresel ağ pazarlama liderlerinin öğretilerini her gün bir yazıyla derliyoruz. Korece, Türkçe, Bulgarca, Rusça, Almanca, Arapça, Tayca, Farsça, Kırgızca ve İngilizce olmak üzere 10 dilde yayındayız.",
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
        "dir": "ltr",
        "og_locale": "bg_BG",
        "ui": {
            "home_title_plain": "Лидерство и мрежов маркетинг — по една статия всеки ден",
            "home_title_html": 'Лидерство и мрежов маркетинг —<br><span class="accent">по една статия всеки ден</span>',
            "home_sub": "Събираме уроците на глобалните лидери в мрежовия маркетинг в една статия на ден. Издаваме на 10 езика: корейски, турски, български, руски, немски, арабски, тайландски, персийски, киргизки и английски.",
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
        "dir": "ltr",
        "og_locale": "ru_RU",
        "ui": {
            "home_title_plain": "Лидерство и сетевой маркетинг — по одной статье каждый день",
            "home_title_html": 'Лидерство и сетевой маркетинг —<br><span class="accent">по одной статье каждый день</span>',
            "home_sub": "Собираем уроки мировых лидеров сетевого маркетинга в одну статью в день. Выходим на 10 языках: корейском, турецком, болгарском, русском, немецком, арабском, тайском, персидском, киргизском и английском.",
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
    {
        "code": "de",
        "label": "Deutsch",
        "html_lang": "de",
        "dir": "ltr",
        "og_locale": "de_DE",
        "ui": {
            "home_title_plain": "Führung und Network Marketing – jeden Tag ein Beitrag",
            "home_title_html": 'Führung und Network Marketing –<br><span class="accent">jeden Tag ein Beitrag</span>',
            "home_sub": "Wir fassen die Lehren globaler Network-Marketing-Leader jeden Tag in einem Beitrag zusammen. Wir schreiben auf 10 Sprachen: Koreanisch, Türkisch, Bulgarisch, Russisch, Deutsch, Arabisch, Thailändisch, Persisch, Kirgisisch und Englisch.",
            "all_posts": "Alle Beiträge",
            "latest": "Neueste Beiträge",
            "read": "Beitrag lesen",
            "min_read": "{n} Min. Lesezeit",
            "prev": "Älterer Beitrag",
            "next": "Neuerer Beitrag",
            "back_all": "Zurück zu allen Beiträgen",
            "shorts_title": "Derselbe Inhalt in 1 Minute als Video",
            "shorts_cta": "Auf YouTube Shorts ansehen",
            "posts_count": "{n} Beiträge",
            "topic": "Thema",
            "coming_tag": "Bald verfügbar",
            "coming_title": "Der deutsche Blog kommt bald",
            "coming_body": "Hier erscheinen bald Beiträge über Führung und Network Marketing auf Deutsch. Sobald sie hinzugefügt werden, aktualisiert sich diese Seite automatisch.",
            "coming_back": "Zum koreanischen Blog",
            "footer_note": "Führung und Network Marketing – jeden Tag ein Beitrag.",
            "home": "Startseite",
        },
    },
    {
        "code": "ar",
        "label": "العربية",
        "html_lang": "ar",
        "dir": "rtl",
        "og_locale": "ar_AR",
        "ui": {
            "home_title_plain": "القيادة والتسويق الشبكي — مقال واحد كل يوم",
            "home_title_html": 'القيادة والتسويق الشبكي —<br><span class="accent">مقال واحد كل يوم</span>',
            "home_sub": "نجمع دروس قادة التسويق الشبكي حول العالم في مقال واحد كل يوم. نصدر بعشر لغات: الكورية والتركية والبلغارية والروسية والألمانية والعربية والتايلاندية والفارسية والقرغيزية والإنجليزية.",
            "all_posts": "جميع المقالات",
            "latest": "أحدث المقالات",
            "read": "اقرأ المقال",
            "min_read": "{n} دقائق قراءة",
            "prev": "المقال السابق",
            "next": "المقال التالي",
            "back_all": "العودة إلى جميع المقالات",
            "shorts_title": "نفس المحتوى في فيديو مدته دقيقة واحدة",
            "shorts_cta": "المشاهدة على YouTube Shorts",
            "posts_count": "{n} مقالات",
            "topic": "الموضوع",
            "coming_tag": "قريبًا",
            "coming_title": "المدونة العربية قادمة قريبًا",
            "coming_body": "ستظهر هنا قريبًا مقالات عن القيادة والتسويق الشبكي باللغة العربية. وسيتم تحديث هذه الصفحة تلقائيًا عند إضافتها.",
            "coming_back": "إلى المدونة الكورية",
            "footer_note": "القيادة والتسويق الشبكي — مقال واحد كل يوم.",
            "home": "الرئيسية",
        },
    },
    {
        "code": "th",
        "label": "ไทย",
        "html_lang": "th",
        "dir": "ltr",
        "og_locale": "th_TH",
        "ui": {
            "home_title_plain": "ภาวะผู้นำและการตลาดเครือข่าย — บทความวันละเรื่อง",
            "home_title_html": 'ภาวะผู้นำและการตลาดเครือข่าย —<br><span class="accent">บทความวันละเรื่อง</span>',
            "home_sub": "เรารวบรวมบทเรียนจากผู้นำการตลาดเครือข่ายระดับโลกไว้ในบทความวันละเรื่อง เผยแพร่ใน 10 ภาษา: เกาหลี ตุรกี บัลแกเรีย รัสเซีย เยอรมัน อาหรับ ไทย เปอร์เซีย คีร์กีซ และอังกฤษ",
            "all_posts": "บทความทั้งหมด",
            "latest": "บทความล่าสุด",
            "read": "อ่านบทความ",
            "min_read": "อ่าน {n} นาที",
            "prev": "บทความก่อนหน้า",
            "next": "บทความถัดไป",
            "back_all": "กลับไปที่บทความทั้งหมด",
            "shorts_title": "เนื้อหาเดียวกันในวิดีโอ 1 นาที",
            "shorts_cta": "ดูบน YouTube Shorts",
            "posts_count": "{n} บทความ",
            "topic": "หัวข้อ",
            "coming_tag": "เร็วๆ นี้",
            "coming_title": "บล็อกภาษาไทยกำลังจะมาเร็วๆ นี้",
            "coming_body": "เร็วๆ นี้จะมีบทความเกี่ยวกับภาวะผู้นำและการตลาดเครือข่ายเป็นภาษาไทยที่นี่ เมื่อเพิ่มบทความแล้ว หน้านี้จะอัปเดตโดยอัตโนมัติ",
            "coming_back": "ไปที่บล็อกภาษาเกาหลี",
            "footer_note": "ภาวะผู้นำและการตลาดเครือข่าย — บทความวันละเรื่อง",
            "home": "หน้าแรก",
        },
    },
    {
        "code": "fa",
        "label": "فارسی",
        "html_lang": "fa",
        "dir": "rtl",
        "og_locale": "fa_IR",
        "ui": {
            "home_title_plain": "رهبری و بازاریابی شبکه‌ای — هر روز یک مقاله",
            "home_title_html": 'رهبری و بازاریابی شبکه‌ای —<br><span class="accent">هر روز یک مقاله</span>',
            "home_sub": "آموزه‌های رهبران جهانی بازاریابی شبکه‌ای را هر روز در یک مقاله گردآوری می‌کنیم. به ۱۰ زبان منتشر می‌شویم: کره‌ای، ترکی، بلغاری، روسی، آلمانی، عربی، تایلندی، فارسی، قرقیزی و انگلیسی.",
            "all_posts": "همهٔ مقالات",
            "latest": "تازه‌ترین مقالات",
            "read": "خواندن مقاله",
            "min_read": "مطالعهٔ {n} دقیقه",
            "prev": "مقالهٔ قبلی",
            "next": "مقالهٔ بعدی",
            "back_all": "بازگشت به همهٔ مقالات",
            "shorts_title": "همین محتوا در ویدیوی یک‌دقیقه‌ای",
            "shorts_cta": "تماشا در YouTube Shorts",
            "posts_count": "{n} مقاله",
            "topic": "موضوع",
            "coming_tag": "به‌زودی",
            "coming_title": "وبلاگ فارسی به‌زودی راه‌اندازی می‌شود",
            "coming_body": "به‌زودی مقالاتی دربارهٔ رهبری و بازاریابی شبکه‌ای به زبان فارسی اینجا منتشر می‌شود. با افزوده شدن مقالات، این صفحه به‌طور خودکار به‌روز می‌شود.",
            "coming_back": "رفتن به وبلاگ کره‌ای",
            "footer_note": "رهبری و بازاریابی شبکه‌ای — هر روز یک مقاله.",
            "home": "صفحهٔ اصلی",
        },
    },
    {
        "code": "ky",
        "label": "Кыргызча",
        "html_lang": "ky",
        "dir": "ltr",
        "og_locale": "ky_KG",
        "ui": {
            "home_title_plain": "Лидерлик жана тармактык маркетинг — күн сайын бир макала",
            "home_title_html": 'Лидерлик жана тармактык маркетинг —<br><span class="accent">күн сайын бир макала</span>',
            "home_sub": "Дүйнөлүк тармактык маркетинг лидерлеринин сабактарын күн сайын бир макалага топтойбуз. 10 тилде чыгарылабыз: корей, түрк, болгар, орус, немис, араб, тай, фарсы, кыргыз жана англис.",
            "all_posts": "Бардык макалалар",
            "latest": "Акыркы макалалар",
            "read": "Макала окуу",
            "min_read": "{n} мүн окуу",
            "prev": "Мурунку макала",
            "next": "Кийинки макала",
            "back_all": "Бардык макалаларга кайтуу",
            "shorts_title": "Ошол эле мазмун 1 мүнөттүк видеодо",
            "shorts_cta": "YouTube Shorts'то көрүү",
            "posts_count": "{n} макала",
            "topic": "Тема",
            "coming_tag": "Жакында",
            "coming_title": "Кыргызча блог жакында ачылат",
            "coming_body": "Жакында бул жерде лидерлик жана тармактык маркетинг тууралуу кыргыз тилиндеги макалалар пайда болот. Макалалар кошулганда, бул барак автоматтык түрдө жаңыланат.",
            "coming_back": "Корей блогуна өтүү",
            "footer_note": "Лидерлик жана тармактык маркетинг — күн сайын бир макала.",
            "home": "Башкы бет",
        },
    },
    {
        "code": "en",
        "label": "English",
        "html_lang": "en",
        "dir": "ltr",
        "og_locale": "en_US",
        "ui": {
            "home_title_plain": "Leadership and Network Marketing — One Post a Day",
            "home_title_html": 'Leadership and Network Marketing —<br><span class="accent">one post a day</span>',
            "home_sub": "We gather the lessons of 20 global network marketing leaders into one post a day. Published in 10 languages: Korean, Turkish, Bulgarian, Russian, German, Arabic, Thai, Persian, Kyrgyz, and English.",
            "all_posts": "All posts",
            "latest": "Latest posts",
            "read": "Read post",
            "min_read": "{n} min read",
            "prev": "Previous post",
            "next": "Next post",
            "back_all": "Back to all posts",
            "shorts_title": "The same idea in a 1-minute video",
            "shorts_cta": "Watch on YouTube Shorts",
            "posts_count": "{n} posts",
            "topic": "Topic",
            "coming_tag": "Coming soon",
            "coming_title": "The English blog is coming soon",
            "coming_body": "Leadership and network marketing posts in English will appear here soon. This page fills in automatically as posts are added.",
            "coming_back": "Go to the Korean blog",
            "footer_note": "Leadership and network marketing — one post a day.",
            "home": "Home",
        },
    },
]
LANG_BY_CODE = {cfg["code"]: cfg for cfg in LANGS}

# About / contact page text (all languages) + WhatsApp number
ABOUT = json.loads((CONTENT_DIR / "about.json").read_text(encoding="utf-8"))
ABOUT_SLUG = "about"

# Trailing "### ✍️ other title ideas" section of a post: shown as a summary box at the top instead
ALT_TITLES_RE = re.compile(r"\n(?:---\s*\n+)?#{2,4}\s*✍️[^\n]*\n+((?:\s*[-*]\s+[^\n]+\n*)+)\s*$")


def split_alt_titles(body: str) -> tuple[str, list[str]]:
    m = ALT_TITLES_RE.search(body)
    if not m:
        return body, []
    items = [re.sub(r"^\s*[-*]\s+", "", ln).replace("**", "").strip() for ln in m.group(1).splitlines() if ln.strip()]
    return body[: m.start()].rstrip() + "\n", items


def whatsapp_url(code: str) -> str:
    return f"https://wa.me/{ABOUT['whatsapp']}?text={quote(ABOUT[code]['msg'])}"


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
MONTHS = {
    "tr": ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
    "bg": ["януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември", "октомври", "ноември", "декември"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
    "ar": ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"],
    "th": ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"],
    "fa": ["ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر"],
    "ky": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}


def format_date(date_str: str, lang: str, long: bool = False) -> str:
    try:
        y, m, d = (int(x) for x in date_str.split("-"))
    except ValueError:
        return date_str
    if lang == "ko":
        return f"{y}년 {m}월 {d}일" if long else f"{y}. {m}. {d}."
    if lang == "en":
        name = MONTHS["en"][m - 1]
        return f"{name} {d}, {y}" if long else f"{name[:3]} {d}, {y}"
    if lang == "th":
        by = y + 543
        if long:
            return f"{d} {MONTHS['th'][m - 1]} {by}"
        return f"{d:02d}/{m:02d}/{by}"
    if lang in ("ar", "fa"):
        if long:
            return f"{d} {MONTHS[lang][m - 1]} {y}"
        return f"{d:02d}/{m:02d}/{y}"
    if long and lang in MONTHS:
        name = MONTHS[lang][m - 1]
        if lang == "bg":
            return f"{d} {name} {y} г."
        if lang == "ru":
            return f"{d} {name} {y} г."
        if lang == "ky":
            return f"{d} {name} {y}-ж."
        if lang == "de":
            return f"{d}. {name} {y}"
        return f"{d} {name} {y}"
    return f"{d:02d}.{m:02d}.{y}"


def compute_reading_minutes(body: str, lang: str = "ko") -> int:
    text = re.sub(r"```.*?```", "", body, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[IMG:[^\]]*\]", "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[#>*`|\-\[\]()]", " ", text)
    chars = len(re.sub(r"\s+", "", text))
    cpm = CHARS_PER_MINUTE_BY_LANG.get(lang, CHARS_PER_MINUTE)
    return max(1, int(round(chars / cpm)))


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


def render_hreflang_alternates(base_url: str, posts_by_lang: dict, slug: str | None = None) -> str:
    """<link rel="alternate" hreflang=...> for every language that has this page."""
    links = []
    for cfg in LANGS:
        code = cfg["code"]
        if slug is not None:
            if slug != ABOUT_SLUG and not any(p["slug"] == slug for p in posts_by_lang.get(code, [])):
                continue
            href = f"{base_url}/{code}/{slug}/"
        else:
            href = f"{base_url}/{code}/"
        links.append(f'<link rel="alternate" hreflang="{code}" href="{html.escape(href, quote=True)}">')
    if slug is not None:
        x_default = f"{base_url}/{DEFAULT_LANG}/{slug}/"
    else:
        x_default = f"{base_url}/{DEFAULT_LANG}/"
    links.append(f'<link rel="alternate" hreflang="x-default" href="{html.escape(x_default, quote=True)}">')
    return "\n".join(links) + "\n"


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
            body, alt_titles = split_alt_titles(body.rstrip() + "\n")
            if "✍️" in body:
                warnings.append(f"{code}/{path.name}: '✍️' title-ideas section was not recognised and stays visible.")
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
                "alt_titles": alt_titles,
                "minutes": compute_reading_minutes(body, code),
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
        if slug and (slug == ABOUT_SLUG or any(p["slug"] == slug for p in langs_posts)):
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
        f'<p class="footer-about"><a href="{root}/{lang_code}/{ABOUT_SLUG}/">{html.escape(ABOUT[lang_code]["nav"])}</a></p>'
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
<html lang="{cfg["html_lang"]}" dir="{cfg.get("dir", "ltr")}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc_title}</title>
<meta name="description" content="{esc_desc}">
{GOOGLE_VERIFY_META}
{render_ga4_head()}{render_adsense_head()}<link rel="canonical" href="{canonical_esc}">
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
<link rel="apple-touch-icon" sizes="180x180" href="{root}/assets/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="Fabl Blog">
<link rel="alternate" type="application/rss+xml" title="{html.escape(SITE_NAME)} — {cfg["label"]}" href="{root}/{lang_code}/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{GOOGLE_FONTS_URL}" rel="stylesheet">
<link rel="stylesheet" href="{root}/assets/style.css">
{render_push_head(cfg["html_lang"])}{extra_head}</head>
<body>
{render_header(lang_code, root, posts_by_lang, slug=current_slug)}
{body_html}
{render_footer(lang_code, root, posts_by_lang)}
{render_push_body(lang_code)}
</body>
</html>
"""


def json_ld_script(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{payload}</script>\n'


def render_push_head(page_lang: str) -> str:
    """OneSignal v16 SDK + init with language tagging. Empty when disabled."""
    if not PUSH_CONFIG.get("enabled") or not PUSH_CONFIG.get("onesignal_app_id"):
        return ""
    app_id = html.escape(str(PUSH_CONFIG["onesignal_app_id"]), quote=True)
    safari = html.escape(str(PUSH_CONFIG.get("safari_web_id") or ""), quote=True)
    lang_js = json.dumps(page_lang)
    init_opts = f'{{ appId: "{app_id}", notifyButton: {{ enable: false }}, welcomeNotification: {{ disable: true }}'
    if safari:
        init_opts += f', safari_web_id: "{safari}"'
    init_opts += " }"
    return (
        '<script src="https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.page.js" defer></script>\n'
        "<script>\n"
        "window.OneSignalDeferred = window.OneSignalDeferred || [];\n"
        f"window.FABL_PUSH_LANG = {lang_js};\n"
        "OneSignalDeferred.push(async function(OneSignal) {\n"
        "  window.__fablOneSignal = OneSignal;\n"
        "  try {\n"
        f"    await OneSignal.init({init_opts});\n"
        f"    OneSignal.User.addTag('lang', {lang_js});\n"
        "    var sync = function () {\n"
        "      var sub = OneSignal.User && OneSignal.User.PushSubscription;\n"
        "      if (sub && sub.optedIn === true) { OneSignal.User.addTag('lang', window.FABL_PUSH_LANG); }\n"
        "    };\n"
        "    try { OneSignal.User.PushSubscription.addEventListener('change', sync); } catch (e) {}\n"
        "    sync();\n"
        "  } catch (e) {}\n"
        "});\n"
        "</script>\n"
    )


def render_push_body(lang_code: str) -> str:
    """Fixed corner push pill + iOS helper toast + subscription script."""
    if not PUSH_CONFIG.get("enabled") or not PUSH_CONFIG.get("onesignal_app_id"):
        return ""
    i18n = PUSH_I18N.get(lang_code, PUSH_I18N["ko"])
    off = html.escape(i18n["off"], quote=True)
    on = html.escape(i18n["on"], quote=True)
    hint = html.escape(i18n["hint"], quote=True)
    return f"""<button type="button" class="push-pill" id="pushToggle" data-lang="{html.escape(lang_code, quote=True)}" data-label-off="{off}" data-label-on="{on}" data-ios-hint="{hint}" aria-pressed="false">
  <span class="push-bell">{BELL_SVG}</span>
  <span class="push-label">{html.escape(i18n["off"])}</span>
</button>
<div class="push-toast" id="pushToast" role="status" aria-live="polite" hidden></div>
<script>
(function () {{
  var btn = document.getElementById("pushToggle");
  var toast = document.getElementById("pushToast");
  if (!btn) return;
  var lang = btn.getAttribute("data-lang") || "ko";
  var labelOff = btn.getAttribute("data-label-off");
  var labelOn = btn.getAttribute("data-label-on");
  var hint = btn.getAttribute("data-ios-hint");
  var isIOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  var standalone = window.navigator.standalone === true || (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches);
  var hideTimer = null;
  function setState(on) {{
    btn.classList.toggle("is-on", !!on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    var lbl = btn.querySelector(".push-label");
    if (lbl) lbl.textContent = on ? labelOn : labelOff;
  }}
  function showToast(msg) {{
    if (!toast) return;
    toast.textContent = msg;
    toast.hidden = false;
    toast.classList.add("is-visible");
    clearTimeout(hideTimer);
    hideTimer = setTimeout(function () {{ toast.classList.remove("is-visible"); toast.hidden = true; }}, 7000);
  }}
  function waitForOneSignal() {{
    return new Promise(function (resolve) {{
      var tries = 0;
      (function check() {{
        if (window.__fablOneSignal) return resolve(window.__fablOneSignal);
        if (tries++ > 80) return resolve(null);
        setTimeout(check, 100);
      }})();
    }});
  }}
  btn.addEventListener("click", async function () {{
    if (btn.classList.contains("is-on")) return;
    if (isIOS && !standalone) {{ showToast(hint); return; }}
    try {{
      var OS = await waitForOneSignal();
      if (!OS) {{ showToast(hint); return; }}
      OS.User.addTag("lang", lang);
      await OS.Notifications.requestPermission();
      var sub = OS.User && OS.User.PushSubscription;
      if (sub && sub.optedIn === true) {{ OS.User.addTag("lang", lang); setState(true); }}
    }} catch (e) {{}}
  }});
  window.OneSignalDeferred = window.OneSignalDeferred || [];
  window.OneSignalDeferred.push(function (OneSignal) {{
    function sync() {{
      var sub = OneSignal.User && OneSignal.User.PushSubscription;
      setState(!!(sub && sub.optedIn === true));
    }}
    try {{ OneSignal.User.PushSubscription.addEventListener("change", sync); }} catch (e) {{}}
    sync();
  }});
}})();
</script>"""


def rfc822_date(date_str: str) -> str:
    from datetime import datetime
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    y, m, d = (int(x) for x in date_str.split("-"))
    wd = datetime(y, m, d).weekday()
    return f"{days[wd]}, {d:02d} {months[m - 1]} {y} 00:00:00 +0000"


def build_feed(posts: list[dict], base_url: str, *, title: str, description: str, link: str, language: str | None) -> str:
    """RSS 2.0 feed for one language (or the aggregated root feed)."""
    self_link = f"{base_url}/{'' if language is None else language + '/'}feed.xml"
    items = []
    for p in posts:
        post_link = f"{base_url}/{p['lang']}/{p['slug']}/"
        cats = "".join(f"<category>{html.escape(t)}</category>" for t in p["tags"])
        enc = ""
        if p["thumb"]:
            enc = f'<enclosure url="{html.escape(base_url + "/" + p["thumb"], quote=True)}" type="image/webp" length="0"/>'
        items.append(
            "    <item>\n"
            f"      <title>{html.escape(p['title'])}</title>\n"
            f"      <link>{html.escape(post_link)}</link>\n"
            f"      <guid isPermaLink=\"true\">{html.escape(post_link)}</guid>\n"
            f"      <pubDate>{rfc822_date(p['date'])}</pubDate>\n"
            f"      <description>{html.escape(p['summary'])}</description>\n"
            f"      <language>{UI_LCL.get(p['lang'], p['lang'])}</language>\n"
            f"      {cats}{enc}\n"
            "    </item>"
        )
    lang_tag = f"    <language>{html.escape(language)}</language>\n" if language else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{html.escape(title)}</title>\n"
        f"    <link>{html.escape(link)}</link>\n"
        f"    <description>{html.escape(description)}</description>\n"
        f"{lang_tag}"
        f'    <atom:link href="{html.escape(self_link, quote=True)}" rel="self" type="application/rss+xml"/>\n'
        f"    <lastBuildDate>{rfc822_date(posts[0]['date']) if posts else rfc822_date(_date.today().isoformat())}</lastBuildDate>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )


def build_all_feeds(posts_by_lang: dict[str, list[dict]], base_url: str) -> None:
    for cfg in LANGS:
        code = cfg["code"]
        posts = posts_by_lang.get(code, [])
        feed = build_feed(
            posts,
            base_url,
            title=f"{SITE_NAME} — {cfg['label']}",
            description=cfg["ui"]["home_sub"],
            link=f"{base_url}/{code}/",
            language=UI_LCL.get(code, code),
        )
        (OUT_DIR / code / "feed.xml").write_text(feed, encoding="utf-8")
    all_posts = [p for code in LANGS_ALL_ORDER for p in posts_by_lang.get(code, [])]
    all_posts.sort(key=lambda p: (p["date"], p["lang"], p["slug"]), reverse=True)
    root_feed = build_feed(
        all_posts,
        base_url,
        title=f"{SITE_NAME} — All languages",
        description="Leadership & Network Marketing — one article every day, in 9 languages.",
        link=f"{base_url}/",
        language=None,
    )
    (OUT_DIR / "feed.xml").write_text(root_feed, encoding="utf-8")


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
      <a class="btn-primary" href="{root}/{DEFAULT_LANG}/"><span class="dir-arrow" aria-hidden="true">←</span>&nbsp;{html.escape(ui["coming_back"])}</a>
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
        extra = render_hreflang_alternates(base_url, posts_by_lang) + json_ld_script(home_graph_ld(base_url)) + json_ld_script(ld)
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
        <a class="hero-about" href="{root}/{code}/{ABOUT_SLUG}/">{html.escape(ABOUT[code]["nav"])}</a>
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
    extra = render_hreflang_alternates(base_url, posts_by_lang) + json_ld_script(home_graph_ld(base_url)) + json_ld_script(ld)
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
    md_html = inject_adsense_units(md_html)
    ad_bottom_html = render_ad_unit(ADSENSE_SLOT_BOTTOM, extra_class="ad-slot-bottom")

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
        arrow_span = f'<span class="dir-arrow" aria-hidden="true">{arrow}</span>'
        label_html = f'{arrow_span} {html.escape(label)}' if cls == "nav-prev" else f'{html.escape(label)} {arrow_span}'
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

    about = ABOUT[code]
    summary_html = ""
    if post["alt_titles"]:
        items = "".join(f"<li>{html.escape(t)}</li>" for t in post["alt_titles"])
        summary_html = f'<aside class="post-points"><p class="post-points-title">{html.escape(about["box"])}</p><ul>{items}</ul></aside>'

    body = f"""<main id="content">
  <div class="post-wrap">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="{root}/{code}/"><span class="dir-arrow" aria-hidden="true">←</span>&nbsp;{html.escape(ui["all_posts"])}</a>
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
      {summary_html}
      <div class="post-body prose">
{md_html}
      </div>
      {ad_bottom_html}
      {render_share_bar(code, canonical, post["title"])}
      {shorts_html}
      {render_contact_card(code, root, with_more=True)}
    </article>
    {post_nav}
    <div class="back-row">
      <a class="btn-ghost" href="{root}/{code}/"><span class="dir-arrow" aria-hidden="true">←</span>&nbsp;{html.escape(ui["back_all"])}</a>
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

    extra = render_hreflang_alternates(base_url, posts_by_lang, slug=post["slug"]) + json_ld_script(ld)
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


def render_share_bar(code: str, url: str, title: str) -> str:
    """SNS share bar shown at the bottom of every post (localized, RTL-safe)."""
    s = SHARE_I18N.get(code, SHARE_I18N["ko"])
    text = f"{title}\n{url}"
    enc_url = quote(url, safe="")
    enc_title = quote(title, safe="")
    enc_text = quote(text, safe="")
    wa_href = f"https://wa.me/?text={enc_text}"
    viber_href = f"viber://forward?text={enc_text}"
    fb_href = f"https://www.facebook.com/sharer/sharer.php?u={enc_url}"
    tg_href = f"https://t.me/share/url?url={enc_url}&text={enc_title}"

    def link_btn(cls: str, href: str, icon: str, label: str, new_tab: bool = True) -> str:
        target = ' target="_blank" rel="noopener noreferrer"' if new_tab else ""
        return (
            f'<a class="share-btn {cls}" href="{html.escape(href, quote=True)}"{target}>'
            f'<span class="share-ico" aria-hidden="true">{SHARE_ICONS[icon]}</span>'
            f'<span class="share-label">{html.escape(label)}</span>'
            "</a>"
        )

    esc_url_attr = html.escape(url, quote=True)
    esc_title_attr = html.escape(title, quote=True)
    esc_copied_attr = html.escape(s["copied"], quote=True)
    return f"""<section class="share-bar" aria-label="{html.escape(s["title"], quote=True)}">
  <p class="share-title">{html.escape(s["title"])}</p>
  <div class="share-actions">
    {link_btn("share-whatsapp", wa_href, "whatsapp", "WhatsApp")}
    {link_btn("share-viber", viber_href, "viber", "Viber", new_tab=False)}
    {link_btn("share-facebook", fb_href, "facebook", "Facebook")}
    {link_btn("share-telegram", tg_href, "telegram", "Telegram")}
    <button type="button" class="share-btn share-copy" data-share-url="{esc_url_attr}" data-copied="{esc_copied_attr}"><span class="share-ico" aria-hidden="true">{SHARE_ICONS["copy"]}</span><span class="share-label" aria-live="polite">{html.escape(s["copy"])}</span></button>
    <button type="button" class="share-btn share-native" data-share-url="{esc_url_attr}" data-share-title="{esc_title_attr}" hidden><span class="share-ico" aria-hidden="true">{SHARE_ICONS["share"]}</span><span class="share-label">{html.escape(s["share"])}</span></button>
  </div>
</section>
<script>
(function () {{
  var bar = document.currentScript && document.currentScript.previousElementSibling;
  if (!bar || !bar.classList || !bar.classList.contains("share-bar")) bar = document.querySelector(".share-bar");
  if (!bar) return;
  var nativeBtn = bar.querySelector(".share-native");
  if (nativeBtn && typeof navigator.share === "function") nativeBtn.hidden = false;
  if (nativeBtn) nativeBtn.addEventListener("click", function () {{
    var payload = {{
      title: nativeBtn.getAttribute("data-share-title") || document.title,
      url: nativeBtn.getAttribute("data-share-url") || window.location.href
    }};
    try {{
      var p = navigator.share(payload);
      if (p && typeof p.catch === "function") p.catch(function () {{}});
    }} catch (e) {{}}
  }});
  var copyBtn = bar.querySelector(".share-copy");
  if (!copyBtn) return;
  var label = copyBtn.querySelector(".share-label");
  var original = label ? label.textContent : "";
  var copied = copyBtn.getAttribute("data-copied") || original;
  var timer = null;
  function legacyCopy(text) {{
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "0";
    ta.style.left = "-9999px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    var ok = false;
    try {{ ok = document.execCommand("copy"); }} catch (e) {{}}
    document.body.removeChild(ta);
    return ok;
  }}
  function showCopied() {{
    if (!label) return;
    copyBtn.classList.add("is-copied");
    label.textContent = copied;
    clearTimeout(timer);
    timer = setTimeout(function () {{
      copyBtn.classList.remove("is-copied");
      label.textContent = original;
    }}, 2200);
  }}
  function fallback(text) {{ if (legacyCopy(text)) showCopied(); }}
  copyBtn.addEventListener("click", function () {{
    var url = copyBtn.getAttribute("data-share-url") || window.location.href;
    if (navigator.clipboard && window.isSecureContext) {{
      navigator.clipboard.writeText(url).then(showCopied, function () {{ fallback(url); }});
    }} else {{
      fallback(url);
    }}
  }});
}})();
</script>"""


def render_contact_card(code: str, root: str, with_more: bool = False) -> str:
    a = ABOUT[code]
    more = f'<a class="contact-more" href="{root}/{code}/{ABOUT_SLUG}/">{html.escape(a["more"])}</a>' if with_more else ""
    return f"""<section class="contact-card">
  <h2>{html.escape(a["contact_title"])}</h2>
  <p>{html.escape(a["contact_body"])}</p>
  <div class="contact-actions"><a class="btn-primary" href="{html.escape(whatsapp_url(code), quote=True)}" target="_blank" rel="noopener noreferrer">{html.escape(a["cta"])}</a>{more}</div>
</section>"""


def build_about_page(cfg: dict, posts_by_lang: dict, base_url: str, default_og: str | None) -> str:
    code, a, root = cfg["code"], ABOUT[cfg["code"]], "../.."
    canonical = f"{base_url}/{code}/{ABOUT_SLUG}/"
    sections = "\n".join(f"<h2>{html.escape(h)}</h2>\n<p>{html.escape(t)}</p>" for h, t in a["sections"])
    body = f"""<main id="content">
  <div class="post-wrap">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="{root}/{code}/"><span class="dir-arrow" aria-hidden="true">←</span>&nbsp;{html.escape(cfg["ui"]["all_posts"])}</a>
    </nav>
    <article class="post">
      <header class="post-header">
        <h1 class="post-title">{html.escape(a["title"])}</h1>
        <p class="about-lead">{html.escape(a["lead"])}</p>
        <div class="post-ornament" aria-hidden="true"><span></span></div>
      </header>
      <div class="post-body prose">
{sections}
      </div>
      {render_contact_card(code, root)}
      <p class="about-note">{html.escape(a["note"])}</p>
    </article>
  </div>
</main>"""
    ld = {
        "@context": "https://schema.org",
        "@type": "AboutPage",
        "name": a["title"],
        "description": a["lead"],
        "url": canonical,
        "inLanguage": code,
        "publisher": {"@type": "Organization", "name": SITE_NAME, "founder": {"@type": "Person", "name": "Semih LEE"}},
    }
    return render_shell(
        lang_code=code,
        root=root,
        posts_by_lang=posts_by_lang,
        current_slug=ABOUT_SLUG,
        title=f'{a["title"]} — {SITE_NAME}',
        description=a["lead"],
        canonical=canonical,
        og_type="website",
        og_image=default_og,
        body_html=body,
        extra_head=render_hreflang_alternates(base_url, posts_by_lang, slug=ABOUT_SLUG) + json_ld_script(ld),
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
<meta name="description" content="Fabl Leadership Academy — 리더십과 네트워크 마케팅을 매일 한 편의 글로 전하는 다국어 블로그 (한국어 · Türkçe · Български · Русский · Deutsch · العربية · ไทย · فارسی · Кыргызча · English)">
<link rel="canonical" href="{html.escape(canonical, quote=True)}">
{GOOGLE_VERIFY_META}
{render_ga4_head()}{render_adsense_head()}{json_ld_script(home_graph_ld(base_url))}<meta http-equiv="refresh" content="0; url=ko/">
<meta name="robots" content="noindex">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{SITE_NAME}">
<meta property="og:description" content="리더십과 네트워크 마케팅, 매일 한 편의 글">
{og_image}
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" sizes="180x180" href="assets/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME} — All languages" href="feed.xml">
<link rel="stylesheet" href="assets/style.css">
{render_push_head('ko')}</head>
<body>
<main class="redirect-page">
  <p class="redirect-brand">{SITE_NAME}</p>
  <p class="redirect-note">한국어 블로그로 이동합니다…</p>
  <p><a class="btn-primary" href="ko/">한국어 블로그 보기 <span class="dir-arrow" aria-hidden="true">→</span></a></p>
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
{GOOGLE_VERIFY_META}
{render_ga4_head()}{render_adsense_head()}<meta name="robots" content="noindex">
<link rel="icon" href="{path_prefix}/assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" sizes="180x180" href="{path_prefix}/assets/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME} — All languages" href="{path_prefix}/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{GOOGLE_FONTS_URL}" rel="stylesheet">
<link rel="stylesheet" href="{path_prefix}/assets/style.css">
{render_push_head('ko')}</head>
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
        rows.append((f"{base_url}/{code}/{ABOUT_SLUG}/", None, "monthly", "0.6"))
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


def home_graph_ld(base_url: str) -> dict:
    """Site-wide JSON-LD (@graph: WebSite + Organization) for homepages."""
    org_id = f"{base_url}/#organization"
    site_id = f"{base_url}/#website"
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": site_id,
                "url": f"{base_url}/",
                "name": SITE_NAME,
                "description": "리더십과 네트워크 마케팅을 매일 한 편의 글로 전하는 10개국어 블로그 (한국어 · Türkçe · Български · Русский · Deutsch · العربية · ไทย · فارسی · Кыргызча · English)",
                "inLanguage": LANGS_ALL_ORDER,
                "publisher": {"@id": org_id},
            },
            {
                "@type": "Organization",
                "@id": org_id,
                "name": SITE_NAME,
                "url": f"{base_url}/",
                "description": "20인의 글로벌 네트워크 마케팅 리더가 남긴 가르침을 매일 한 편의 글로 정리하는 10개국어 블로그입니다.",
                "logo": {
                    "@type": "ImageObject",
                    "url": f"{base_url}/assets/icon-512.png",
                    "width": 512,
                    "height": 512,
                },
                "founder": {"@type": "Person", "name": "Semih LEE"},
            },
        ],
    }


def _md_text(value: str) -> str:
    """Flatten a plain-text title for safe use inside a Markdown link label."""
    return " ".join(str(value).split()).replace("[", "\\[").replace("]", "\\]")


def build_llms_txt(posts_by_lang: dict[str, list[dict]], base_url: str) -> str:
    """llms.txt (https://llmstxt.org) — regenerated on every build from live posts."""
    lines: list[str] = [
        f"# {SITE_NAME}",
        "",
        "> 20인의 글로벌 네트워크 마케팅 리더가 남긴 가르침을 매일 한 편의 글로 정리하는 10개국어 블로그입니다. 리더십과 네트워크 마케팅을 주제로 한국어·터키어·불가리아어·러시아어·독일어·아랍어·태국어·페르시아어·키르기스어·영어로 발행합니다.",
        "",
        "FABL Leadership Academy가 운영하며, 애터미 본사의 공식 사이트가 아닙니다. 개인별 결과나 수입을 보장하지 않습니다.",
        "",
        "## Homepages",
        "",
    ]
    for cfg in LANGS:
        code = cfg["code"]
        count = len(posts_by_lang.get(code, []))
        lines.append(f"- [{_md_text(cfg['label'])} ({code})]({base_url}/{code}/) — {count} posts")
    lines += ["", "## About", ""]
    for cfg in LANGS:
        code = cfg["code"]
        lines.append(f"- [{_md_text(ABOUT[code]['nav'])} ({cfg['label']})]({base_url}/{code}/{ABOUT_SLUG}/)")
    lines += ["", "## Posts", ""]
    for cfg in LANGS:
        code = cfg["code"]
        posts = sorted(posts_by_lang.get(code, []), key=lambda p: p["slug"])
        if not posts:
            continue
        lines.append(f"### {cfg['label']} ({code})")
        lines.append("")
        for p in posts:
            lines.append(f"- [{_md_text(p['title'])}]({base_url}/{code}/{p['slug']}/) — {p['date']}")
        lines.append("")
    lines += [
        "## Resources",
        "",
        f"- [Sitemap]({base_url}/sitemap.xml) — every page on the site",
        f"- [posts.json]({base_url}/posts.json) — machine-readable index of every post (title, url, date, summary, tags, image, reading time)",
        f"- [RSS feed (all languages)]({base_url}/feed.xml) — per-language feeds at /<lang>/feed.xml",
        f"- [robots.txt]({base_url}/robots.txt)",
        "",
    ]
    return "\n".join(lines)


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
            if not target or target.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:", "viber://", "whatsapp://", "tg://")):
                continue
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", target):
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
            if (
                static_file.name in ("manifest.webmanifest", "OneSignalSDKWorker.js", "ads.txt")
                or (static_file.name.startswith("google") and static_file.suffix == ".html")
            ):
                shutil.copy2(static_file, OUT_DIR / static_file.name)
            else:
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
        (lang_dir / ABOUT_SLUG).mkdir(exist_ok=True)
        (lang_dir / ABOUT_SLUG / "index.html").write_text(
            build_about_page(cfg, posts_by_lang, base_url, default_og), encoding="utf-8"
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
    (OUT_DIR / "llms.txt").write_text(build_llms_txt(posts_by_lang, base_url), encoding="utf-8")
    build_all_feeds(posts_by_lang, base_url)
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
