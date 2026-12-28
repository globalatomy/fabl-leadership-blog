# Fabl Leadership Academy — 다국어 블로그 (fabl-leadership-blog)

리더십과 네트워크 마케팅 글을 매일 한 편씩 쌓아 가는 **독립 다국어 정적 블로그**입니다.

- 🌐 라이브: **https://blog.atomyfabl.com/**
- 📰 글 목록 JSON: **https://blog.atomyfabl.com/posts.json**
- 🗂 저장소: https://github.com/globalatomy/fabl-leadership-blog

한국어(`ko`)로 시작했고, `tr`(Türkçe) · `bg`(Български) · `ru`(Русский) 폴더가 미리 준비되어 있습니다.
해당 언어 폴더에 글(`.md`)이 1편 이상 들어오면 "준비 중" 페이지가 자동으로 진짜 글 목록으로 바뀝니다.

---

## 0. 자동 작업(피클 등)이 지킬 것

- 시작 전에 `git pull --rebase origin main` 으로 최신본을 받습니다. 강제 푸시(`--force`)는 하지 않습니다.
- 새 글은 `content/<언어>/` 와 `assets/<slug>/` 에만 추가합니다. `build.py` · `deploy.sh` · `static/` · `content/about.json` 은 고치지 않습니다.
- 글 맨 아래의 `### ✍️ 다른 제목 아이디어` 와 목록은 지금 형식 그대로 씁니다. `build.py` 가 글 위쪽 「이 글에서 다루는 이야기」 상자로 옮겨 보여 줍니다. 검색 로봇에게만 보이게 숨기지 않습니다(구글 스팸 정책).
- 소개·연락 페이지(`/<언어>/about/`)와 글 끝 연락 상자는 `content/about.json` 하나에서 만들어집니다.

## 1. 구조

```
fabl-leadership-blog/
├── build.py                  # 정적 사이트 생성기 (파이썬 표준 라이브러리만 사용)
├── deploy.sh                 # 빌드 → main 푸시 → gh-pages(배포 브랜치) 미러 푸시
├── content/
│   ├── ko/                   # 한국어 글 (markdown + YAML frontmatter)
│   │   ├── 001-fear-and-others-opinions.md
│   │   ├── 002-posture-no-chasing.md
│   │   ├── 003-consistency-and-grit.md
│   │   └── 004-mastering-the-invitation.md
│   ├── tr/                   # Türkçe (0편 → "Yakında" 준비 중 페이지)
│   ├── bg/                   # Български (0편 → 준비 중 페이지)
│   └── ru/                   # Русский (0편 → 준비 중 페이지)
├── assets/
│   └── <slug>/               # 모든 언어가 함께 쓰는 최적화 이미지 (WebP)
│       ├── img-1.webp        # 대표 이미지 (카드·OG 이미지)
│       ├── img-2.webp
│       ├── img-3.webp
│       ├── diagram.webp
│       └── shorts.webp       # YouTube Shorts 9:16 커버 (선택)
├── static/
│   ├── style.css             # 사이트 스타일 (warm ivory · deep navy · muted gold)
│   └── favicon.svg
├── tools/
│   └── optimize_images.py    # PNG/JPG → WebP 변환 도우미 (Pillow 필요)
├── docs/                     # ← build.py가 만드는 결과물
│   ├── index.html            # 루트 → ko/ 로 이동
│   ├── ko/ · tr/ · bg/ · ru/
│   ├── assets/               # 복사된 이미지 + style.css + favicon.svg
│   ├── CNAME                 # blog.atomyfabl.com (커스텀 도메인, build.py가 자동 생성)
│   ├── posts.json            # 다른 앱에서 읽어 가는 글 목록 JSON
│   ├── sitemap.xml · robots.txt · 404.html · .nojekyll
└── README.md
```

**배포 방식**

- `main` 브랜치: 원본(글·이미지·build.py) + `docs/` 빌드 결과
- `gh-pages` 브랜치(루트): `docs/` 내용을 그대로 올린 **실제 서빙 브랜치** (GitHub Pages 소스)
- `deploy.sh`가 `python3 build.py` → `main` 푸시 → `gh-pages` 미러 푸시를 한 번에 처리합니다.
- 커스텀 도메인: Cloudflare `blog.atomyfabl.com` → CNAME `globalatomy.github.io` (DNS only) + `docs/CNAME`

- **이미지는 언어별로 복제하지 않습니다.** 같은 주제의 `tr`/`bg`/`ru` 글도 `assets/<slug>/`의 같은 이미지를 가리킵니다.
- `docs/`는 생성물이므로 직접 고치지 마세요. `python3 build.py`로 언제든 다시 만들 수 있습니다.

---

## 2. 새 글 추가하기 (매일 루틴)

### ① 이미지 최적화 → `assets/<slug>/`

```bash
# 예: nm-blog/005-my-topic/img-1.png, img-2.png, img-3.png, diagram.png 를 WebP로 변환
python3 tools/optimize_images.py nm-blog/005-my-topic 005-my-topic \
  --shorts-url https://youtube.com/shorts/XXXXXXXXXXX
```

- 최대 너비 1200px · 품질 82 · WebP (method=6) → PNG 대비 약 **90% 이상** 절감
- 출력: `assets/005-my-topic/img-1.webp`, `img-2.webp`, `img-3.webp`, `diagram.webp`, (Shorts 커버) `shorts.webp`
- 도우미 스크립트는 `Pillow`가 필요합니다 (`pip install pillow`). `build.py`는 추가 패키지가 필요 없습니다.

### ② 글 파일 쓰기 → `content/<lang>/<slug>.md`

```markdown
---
title: "글 제목"
date: 2026-12-29
topic_id: "2-6"
topic_title: "주제 이름"
slug: "005-my-topic"
summary: "카드와 검색 결과에 보여 줄 한두 문장 요약."
tags: [네트워크마케팅, 리더십, 자기계발]
youtube_shorts_url: "https://youtube.com/shorts/XXXXXXXXXXX"
lang: ko
---

# 글 제목

> 📚 글로벌 네트워크 마케팅 리더 20인 · 주제 2-6 「주제 이름」

![일러스트 설명](img-1.webp)

## 첫 번째 소제목

본문...
```

| 필드 | 필수 | 설명 |
|---|---|---|
| `title` | ✓ | 글 제목. 페이지 `<h1>`과 카드 제목으로 쓰입니다. |
| `date` | ✓ | `YYYY-MM-DD`. 목록 정렬과 이전/다음 글에 쓰입니다. |
| `slug` | ✓ | URL 주소이자 `assets/<slug>/` 폴더 이름. 영문 소문자·숫자·하이픈 |
| `summary` | 권장 | 카드 요약 · `<meta name="description">` · OG 설명 |
| `tags` | 권장 | `[태그1, 태그2]` 또는 `- 태그` 줄 목록 |
| `topic_id` / `topic_title` | 선택 | 카드·글 상단의 `주제 2-3 · 두려움과 남의 시선` 배지 |
| `youtube_shorts_url` | 선택 | 있으면 글 끝에 Shorts 링크 카드가 붙습니다 |
| `lang` | ✓ | 폴더 언어 코드와 같게 (`ko` / `tr` / `bg` / `ru`) |

**본문 작성 규칙 (build.py 내장 마크다운 렌더러가 지원하는 문법)**

- 제목 `#`(첫 h1은 페이지 제목으로 대체됨) · 소제목 `##` `###` · 인용 `>` · 목록 `-` / `1.` · 표 `| ... |`
- 굵게 `**...**`, 기울임 `*...*`, 인라인 코드 `` `...` ``, 가로선 `---`, 링크 `[글자](https://...)`, 맨 URL 자동 링크
- 이미지: `![설명](img-1.webp)` — 파일 이름만 쓰면 `assets/<slug>/`에서 찾습니다
- 맨 아래 `🏷️ 태그` 다음 줄에 `#해시태그`만 나열하면 예쁜 태그 칩으로 바뀝니다
- 다른 언어 글도 **같은 `slug`** 로 만들면 상단 언어 전환기가 그 글의 해당 언어 버전으로 바로 연결됩니다

### ③ 빌드 & 배포

```bash
./deploy.sh "post: 005-my-topic (ko)"               # 빌드 + main/gh-pages 푸시까지 한 번에

# 또는 단계별로:
python3 build.py                                   # docs/ 전체 재생성 + 깨진 링크/이미지 검사
python3 build.py --serve 8000                      # 로컬 미리보기 http://localhost:8000/
git add -A && git commit -m "post: 005-my-topic (ko)" && git push origin main
./deploy.sh                                        # docs/ → gh-pages 브랜치로 미러 푸시
```

GitHub Pages는 `gh-pages` 브랜치(루트)를 서빙하며, 푸시 후 1분 안팎으로 **https://blog.atomyfabl.com/** 에 반영됩니다.
GitHub Actions나 별도 빌드 서버는 필요 없습니다.

---

## 3. `posts.json` — 다른 앱에서 글 목록 가져가기

`build.py`가 만들 때마다 `docs/posts.json`을 자동으로 갱신합니다.
(https://blog.atomyfabl.com/posts.json)

```json
{
  "site": "Fabl Leadership Academy",
  "base_url": "https://blog.atomyfabl.com",
  "generated": "2026-12-28",
  "count": 4,
  "posts": [
    {
      "title": "초대가 어렵다면, 설명 대신 '예고편'만 보여주세요 — 11명 리더의 초대 기술",
      "lang": "ko",
      "date": "2026-12-28",
      "topic_id": "5-2",
      "topic_title": "초대",
      "slug": "004-mastering-the-invitation",
      "url": "https://blog.atomyfabl.com/ko/004-mastering-the-invitation/",
      "summary": "초대는 사냥이 아니라 선물이고, 설명이 아니라 예고편입니다. ...",
      "tags": ["네트워크마케팅", "초대", "..."],
      "image": "https://blog.atomyfabl.com/assets/004-mastering-the-invitation/img-1.webp",
      "youtube_shorts_url": "https://youtube.com/shorts/AbElos1lGOs",
      "reading_minutes": 7
    }
  ]
}
```

- 최신 글이 먼저(`date` 내림차순) 나옵니다.
- `url`과 `image`는 모두 절대 주소라서 그대로 불러 쓸 수 있습니다.
- 지금은 `lang: "ko"` 글만 있으며, `tr`/`bg`/`ru` 글이 추가되면 자동으로 함께 실립니다.

---

## 4. 언어 설정

| 코드 | 표시 이름 | 상태 | 경로 |
|---|---|---|---|
| `ko` | 한국어 | 라이브 (4편) | `/ko/` |
| `tr` | Türkçe | 준비 중 | `/tr/` |
| `bg` | Български | 준비 중 | `/bg/` |
| `ru` | Русский | 준비 중 | `/ru/` |

- 빈 언어 폴더는 "준비 중 / Coming soon" 안내 페이지를 보여 줍니다. `content/<lang>/`에 `.md`가 추가되면 자동으로 글 목록으로 바뀝니다.
- 새 언어를 더하려면 `build.py`의 `LANGS` 목록에 항목(표시 이름·UI 문구)을 하나 추가하고 `content/<code>/` 폴더를 만들면 됩니다.
- 사이트 주소는 `build.py`의 `DEFAULT_BASE_URL`(또는 `--base-url`)로 정합니다. 현재 값은 `https://blog.atomyfabl.com` 입니다.
- 커스텀 도메인 `blog.atomyfabl.com` 은 `docs/CNAME`으로 자동 생성되며(기본값 `DEFAULT_CNAME`, `--cname ""`로 끌 수 있음), Cloudflare DNS(CNAME `globalatomy.github.io`, DNS only)와 함께 GitHub Pages가 HTTPS로 서빙합니다. `www`/`globalatomy.github.io/fabl-leadership-blog/` 주소는 커스텀 도메인으로 자동 연결됩니다.

---

## 5. 디자인 토큰

| 항목 | 값 |
|---|---|
| 배경 (warm ivory) | `#faf8f4` |
| 보조 배경 | `#f3eee4` |
| 본문 네이비 | `#16243d` |
| 포인트 골드 | `#b08a4f` |
| 폰트 | `Noto Sans KR` (Google Fonts) · 시스템 폰트 폴백 |
| 레이아웃 | 모바일 우선, 카드 2열(≥780px), 본문 단 폭 748px |

---

## 6. 시드 콘텐츠 (한국어 4편)

| # | slug | 날짜 | 주제 | 한국어 Shorts |
|---|---|---|---|---|
| 001 | `001-fear-and-others-opinions` | 2026-12-27 | 2-3 두려움과 남의 시선 | https://youtube.com/shorts/SXcDREbk36M |
| 002 | `002-posture-no-chasing` | 2026-12-27 | 2-4 포스처: 매달리지 않는 자세 | https://youtube.com/shorts/ZCAeb0Kslfk |
| 003 | `003-consistency-and-grit` | 2026-12-28 | 2-5 꾸준함과 끈기 | https://youtube.com/shorts/AWE2cXI4S7Y |
| 004 | `004-mastering-the-invitation` | 2026-12-28 | 5-2 초대 | https://youtube.com/shorts/AbElos1lGOs |
