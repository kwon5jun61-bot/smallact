# -*- coding: utf-8 -*-
"""
홈(index.html)에 검색엔진용 정적 내용을 넣는다 — 여러 번 실행해도 결과가 같다.

넣는 것
  1) <head>: <meta name="robots" content="max-image-preview:large" /> (없을 때만)
  2) <head>: <!-- SEO_HEAD_START --> ... <!-- SEO_HEAD_END -->
       - 소유확인 메타 태그 2개(data/seo-verification.json 의 google / naver 값이 있으면)
       - Organization + WebSite JSON-LD
       - 홈 전용 스타일(아래 '섹션별 뉴스' 안내 상자)
  3) <footer ...> 바로 앞: <!-- SEO_STATIC_LINKS_START --> ... <!-- SEO_STATIC_LINKS_END -->
       - 섹션·지역·주제·전체기사·소개·문의 링크 (크롤러가 실제 <a href>로 읽을 수 있게)
       - 최신 기사 30건의 실제 <a href="/article/....html"> 링크

data/seo-verification.json 예:
    {"google": "복사한 content 값", "naver": "복사한 content 값"}
값이 없으면 그 자리에 안내 주석만 남는다(지어내지 않음).

사용법:
    python update_home_static.py
    python update_home_static.py --base "D:\\kicn_ai_newsroom\\website_kicn_kr"
"""
from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys

import seo_kit

HERE = pathlib.Path(__file__).resolve().parent
HEAD_START = "<!-- SEO_HEAD_START -->"
HEAD_END = "<!-- SEO_HEAD_END -->"
BODY_START = "<!-- SEO_STATIC_LINKS_START -->"
BODY_END = "<!-- SEO_STATIC_LINKS_END -->"

DIRECTORY_CSS = """
    .seo-static-directory { max-width: 1100px; margin: 26px auto 0; padding: 20px 18px 22px; background: #FFFFFF; border: 2px solid #122D6E; border-radius: 12px; box-shadow: 0 4px 0 rgba(18,45,110,0.12); text-align: left; }
    .seo-static-directory h2 { font-size: 1.05rem; color: #122D6E; margin: 0 0 10px; padding-left: 10px; border-left: 5px solid #122D6E; }
    .seo-static-directory h2 + * { margin-top: 0; }
    .seo-static-directory .dir-links { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 18px; }
    .seo-static-directory .dir-links a { display: inline-block; font-size: 0.85rem; padding: 4px 10px; border: 1px solid #D6DFEE; border-radius: 999px; background: #F8FAFF; color: #122D6E; text-decoration: none; }
    .seo-static-directory .dir-links a:hover { background: #E8EEFA; }
    .seo-static-directory .dir-latest { list-style: none; padding: 0; margin: 0; columns: 2; column-gap: 28px; }
    .seo-static-directory .dir-latest li { break-inside: avoid; padding: 5px 0; border-bottom: 1px dashed #D6DFEE; font-size: 0.9rem; line-height: 1.5; }
    .seo-static-directory .dir-latest a { color: #141B2D; text-decoration: none; }
    .seo-static-directory .dir-latest a:hover { text-decoration: underline; color: #122D6E; }
    .seo-static-directory .dir-date { color: #6B7280; font-size: 0.78rem; white-space: nowrap; }
    @media (max-width: 680px) { .seo-static-directory .dir-latest { columns: 1; } }
"""


def _strip_block(text: str, start: str, end: str) -> str:
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\s*", re.S)
    return pattern.sub("", text)


def _load_verification(base: pathlib.Path) -> dict:
    data = {}
    path = base / "data" / "seo-verification.json"
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
    except Exception:
        data = {}
    out = {}
    for key in ("google", "naver"):
        value = str(data.get(key) or "").strip()
        # 값은 영문·숫자·-·_ 만 허용(따옴표 등으로 HTML이 깨지는 것 방지)
        if value and re.fullmatch(r"[A-Za-z0-9_\-]{8,120}", value):
            out[key] = value
    return out


def _verification_html(verification: dict) -> str:
    lines = []
    if verification.get("google"):
        lines.append(f'  <meta name="google-site-verification" content="{verification["google"]}" />')
    else:
        lines.append('  <!-- 구글 소유확인: data/seo-verification.json 의 "google" 값이 들어가면 이 주석이 메타 태그로 바뀝니다 -->')
    if verification.get("naver"):
        lines.append(f'  <meta name="naver-site-verification" content="{verification["naver"]}" />')
    else:
        lines.append('  <!-- 네이버 소유확인: data/seo-verification.json 의 "naver" 값이 들어가면 이 주석이 메타 태그로 바뀝니다 -->')
    return "\n".join(lines) + "\n"


def _head_block(base: pathlib.Path) -> str:
    verification = _load_verification(base)
    jsonld = seo_kit.jsonld_script([seo_kit.organization_jsonld(base), seo_kit.website_jsonld()])
    return (
        f"{HEAD_START}\n"
        "  <meta name=\"robots\" content=\"max-image-preview:large\" />\n"
        f"{_verification_html(verification)}"
        f"  {jsonld}\n"
        f"  <style>{DIRECTORY_CSS}  </style>\n"
        f"  {HEAD_END}\n"
    )


def _directory_block(base: pathlib.Path, articles: list) -> str:
    sections = seo_kit.load_sections(base)
    regions = seo_kit.load_regions(base).get("regions") or []
    topics = seo_kit.load_topics(base).get("topics") or []
    links = ['<a href="/archive.html">전체 기사 목록</a>']
    links += [f'<a href="/section/{html.escape(s["slug"], quote=True)}.html">{html.escape(s["name"])}</a>' for s in sections]
    links += [f'<a href="/region/{html.escape(r["slug"], quote=True)}.html">{html.escape(r["name"])} 지역</a>' for r in regions]
    links += [f'<a href="/topic/{html.escape(t["slug"], quote=True)}.html">{html.escape(t["name"])}</a>' for t in topics]
    links += ['<a href="/author/">기자별 기사</a>', '<a href="/about.html">신문사 소개</a>', '<a href="/contact.html">제보·문의</a>']

    latest = sorted(articles, key=lambda a: ((a.get("date") or ""), (a.get("id") or "")), reverse=True)[:30]
    li = "".join(
        f'<li><a href="/article/{html.escape(a.get("id") or "", quote=True)}.html">{html.escape(a.get("title") or "")}</a> '
        f'<span class="dir-date">{html.escape(a.get("date") or "")}</span></li>'
        for a in latest
    )
    return (
        f"{BODY_START}\n"
        '  <section class="seo-static-directory" aria-label="섹션별 뉴스와 최신 기사 안내">\n'
        '    <h2>📚 섹션별 뉴스 · 지역 · 주제별 기사</h2>\n'
        f'    <div class="dir-links">{"".join(links)}</div>\n'
        f'    <h2>🆕 최신 기사</h2>\n'
        f'    <ul class="dir-latest">{li}</ul>\n'
        "  </section>\n"
        f"  {BODY_END}\n"
    )


def update_home(base_dir=None) -> dict:
    base = pathlib.Path(base_dir or HERE)
    index_path = base / "index.html"
    if not index_path.exists():
        raise FileNotFoundError(f"index.html 을 찾지 못했습니다: {index_path}")
    text = index_path.read_text(encoding="utf-8")
    original = text
    articles = seo_kit.load_articles(base)

    # 1) 지난 번에 넣은 블록은 지우고 다시 넣는다(여러 번 실행해도 같음)
    text = _strip_block(text, HEAD_START, HEAD_END)
    text = _strip_block(text, BODY_START, BODY_END)

    # 2) head
    if text.count("<meta name=\"robots\" content=\"max-image-preview:large\"") == 0:
        # 기존 robots 메타가 있으면 그대로 두고(아래 head 블록에 max-image-preview를 넣음)
        pass
    if "</head>" not in text:
        raise RuntimeError("index.html 에 </head> 가 없습니다.")
    text = text.replace("</head>", _head_block(base) + "</head>", 1)

    # RSS 발견 링크가 없으면 넣는다
    if 'type="application/rss+xml"' not in text.split("</head>", 1)[0]:
        text = text.replace(
            "</head>",
            '  <link rel="alternate" type="application/rss+xml" title="경인기독교신문 smallact RSS" href="https://smallact.kr/rss.xml" />\n</head>',
            1,
        )

    # 3) 본문 정적 안내 상자 — <footer ...> 바로 앞
    m = re.search(r'[ \t]*<footer\b', text)
    if not m:
        raise RuntimeError("index.html 에 <footer> 가 없습니다.")
    block = _directory_block(base, articles)
    text = text[:m.start()] + "\n" + block + "\n" + text[m.start():]

    index_path.write_text(text, encoding="utf-8", newline="\n")
    verification = _load_verification(base)
    return {
        "changed": text != original,
        "articles_linked": min(30, len(articles)),
        "google_verification": bool(verification.get("google")),
        "naver_verification": bool(verification.get("naver")),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="홈(index.html)에 정적 링크·JSON-LD·소유확인 자리 넣기")
    parser.add_argument("--base", default=str(HERE), help="사이트 루트 폴더")
    args = parser.parse_args(argv)
    stats = update_home(args.base)
    print("[홈 정적 내용 반영] " + ", ".join(f"{k}={v}" for k, v in stats.items()))
    if not stats["google_verification"] or not stats["naver_verification"]:
        print("  · 소유확인 코드가 아직 없습니다. data/seo-verification.json 에 google / naver 값을 넣고 다시 실행하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
