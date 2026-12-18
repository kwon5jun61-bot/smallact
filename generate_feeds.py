# -*- coding: utf-8 -*-
"""
smallact.kr 피드(사이트맵·뉴스 사이트맵·RSS·robots.txt) 생성기 — 개선판.

기존 generate_feeds.py 를 이 파일로 바꾸고 실행하면:
  1) (가능하면) build_articles.build_articles() 로 기사 페이지를 다시 만들고
  2) generate_hubs.build_hubs() 로 섹션·지역·주제·기자·아카이브 페이지를 만들고
  3) sitemap.xml · news-sitemap.xml · rss.xml · robots.txt 를 다시 씁니다.

달라진 점
  - sitemap.xml: 홈 + 기사 전체 + 허브 페이지 전체. lastmod 는 YYYY-MM-DD.
  - news-sitemap.xml: '지금부터 48시간 안에 발행'된 기사만(Google 규격). 발행일은 시간대 포함 ISO 형식.
  - rss.xml: 각 item 의 description 에 본문 전체를 넣음(네이버 RSS 제출 규격).
             pubDate 는 기사마다 approved_at 의 실제 시각(없으면 그 날 06:00 KST).
  - robots.txt: 승인 대기 기사 파일(/data/pending_articles.json) 수집 차단 안내 추가.

사용법(사이트 루트에서):
    python generate_feeds.py
    python generate_feeds.py --base "D:\\kicn_ai_newsroom\\website_kicn_kr"
    python generate_feeds.py --skip-articles   # 기사 HTML 재생성은 건너뛰기
"""
from __future__ import annotations

import argparse
import datetime
import email.utils
import html as html_lib
import pathlib
import sys
import xml.etree.ElementTree as ET
import xml.sax.saxutils as saxutils

import seo_kit

HERE = pathlib.Path(__file__).resolve().parent


def _write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def _xml_escape(text) -> str:
    return saxutils.escape(str(text if text is not None else ""))


def _sorted_articles(articles: list) -> list:
    return sorted(articles, key=lambda a: ((a.get("date") or ""), (a.get("id") or "")), reverse=True)


def _latest_date(articles: list, fallback: str) -> str:
    return max((a.get("date") or "" for a in articles), default=fallback) or fallback


def collect_hub_urls(base: pathlib.Path, articles: list) -> list:
    """[(loc, lastmod, changefreq, priority), ...] 허브 페이지 목록."""
    latest = _latest_date(articles, datetime.datetime.now(seo_kit.KST).date().isoformat())
    urls = [
        (f"{seo_kit.SITE_URL}/section/", latest, "weekly", "0.7"),
        (f"{seo_kit.SITE_URL}/region/", latest, "weekly", "0.5"),
        (f"{seo_kit.SITE_URL}/topic/", latest, "weekly", "0.5"),
        (f"{seo_kit.SITE_URL}/author/", latest, "weekly", "0.4"),
        (f"{seo_kit.SITE_URL}/archive.html", latest, "daily", "0.7"),
        (f"{seo_kit.SITE_URL}/about.html", latest, "monthly", "0.3"),
        (f"{seo_kit.SITE_URL}/contact.html", latest, "monthly", "0.3"),
    ]
    for s in seo_kit.load_sections(base):
        items = [a for a in articles if (a.get("section") or "") == s["name"]]
        urls.append((f'{seo_kit.SITE_URL}/section/{s["slug"]}.html', _latest_date(items, latest), "weekly", "0.7"))
    # 데이터에만 있는 섹션(설정에 없는 섹션)
    known = {s["name"] for s in seo_kit.load_sections(base)}
    for sec in {a.get("section") or "" for a in articles} - known:
        if sec:
            items = [a for a in articles if (a.get("section") or "") == sec]
            urls.append((seo_kit.section_url(sec, base), _latest_date(items, latest), "weekly", "0.7"))
    reg_cfg = seo_kit.load_regions(base)
    for r in reg_cfg.get("regions") or []:
        kws = r.get("keywords") or []
        items = [a for a in articles if any(k and k in " ".join([a.get("title") or "", a.get("subtitle") or "", a.get("lead") or "", a.get("badge") or ""]) for k in kws)]
        if len(items) >= int(reg_cfg.get("min_articles") or 2):
            urls.append((f'{seo_kit.SITE_URL}/region/{r["slug"]}.html', _latest_date(items, latest), "weekly", "0.5"))
    top_cfg = seo_kit.load_topics(base)
    for t in top_cfg.get("topics") or []:
        kws = t.get("keywords") or []
        items = [a for a in articles if any(k and k in " ".join([a.get("title") or "", a.get("subtitle") or "", a.get("lead") or "", a.get("badge") or ""]) for k in kws)]
        if len(items) >= int(top_cfg.get("min_articles") or 3):
            urls.append((f'{seo_kit.SITE_URL}/topic/{t["slug"]}.html', _latest_date(items, latest), "weekly", "0.5"))
    for by in sorted({(a.get("author") or "경인기독교신문 편집국").strip() for a in articles}):
        items = [a for a in articles if (a.get("author") or "경인기독교신문 편집국").strip() == by]
        urls.append((seo_kit.author_url(by), _latest_date(items, latest), "monthly", "0.4"))
    return urls


def build_sitemap(base: pathlib.Path, articles: list) -> str:
    latest = _latest_date(articles, datetime.datetime.now(seo_kit.KST).date().isoformat())
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        f'  <url><loc>{_xml_escape(seo_kit.SITE_URL + "/")}</loc><lastmod>{_xml_escape(latest)}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>',
    ]
    seen = {seo_kit.SITE_URL + "/"}
    for loc, lastmod, freq, prio in collect_hub_urls(base, articles):
        if loc in seen:
            continue
        seen.add(loc)
        lines.append(
            f'  <url><loc>{_xml_escape(loc)}</loc><lastmod>{_xml_escape(lastmod)}</lastmod>'
            f'<changefreq>{freq}</changefreq><priority>{prio}</priority></url>'
        )
    for a in _sorted_articles(articles):
        url = seo_kit.article_url(a.get("id"))
        if url in seen:
            continue
        seen.add(url)
        lines.append(
            f'  <url><loc>{_xml_escape(url)}</loc><lastmod>{_xml_escape(a.get("date"))}</lastmod>'
            f'<changefreq>monthly</changefreq><priority>0.8</priority></url>'
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_news_sitemap(articles: list, now: datetime.datetime) -> str:
    cutoff = now - datetime.timedelta(hours=48)
    recent = [a for a in _sorted_articles(articles) if seo_kit.pub_datetime(a) >= cutoff][:1000]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">',
    ]
    for a in recent:
        dt = seo_kit.iso_datetime(seo_kit.pub_datetime(a))
        lines.extend([
            "  <url>",
            f'    <loc>{_xml_escape(seo_kit.article_url(a.get("id")))}</loc>',
            "    <news:news>",
            "      <news:publication>",
            f"        <news:name>{_xml_escape(seo_kit.ORG_NAME)}</news:name>",
            "        <news:language>ko</news:language>",
            "      </news:publication>",
            f"      <news:publication_date>{_xml_escape(dt)}</news:publication_date>",
            f"      <news:title>{_xml_escape(a.get('title'))}</news:title>",
            "    </news:news>",
            "  </url>",
        ])
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def _rss_body_html(a: dict) -> str:
    parts = []
    lead = (a.get("lead") or "").strip()
    if lead:
        parts.append(f"<p><strong>{html_lib.escape(lead)}</strong></p>")
    for para in (a.get("body") or []):
        text = str(para).strip()
        if not text:
            continue
        if text.startswith("■"):
            parts.append(f"<h3>{html_lib.escape(text.lstrip('■ ').strip())}</h3>")
        else:
            parts.append(f"<p>{html_lib.escape(text)}</p>")
    return "".join(parts)


def build_rss(base: pathlib.Path, articles: list, now: datetime.datetime) -> str:
    items = []
    for a in _sorted_articles(articles):
        aid = a.get("id") or ""
        url = seo_kit.article_url(aid)
        dt = seo_kit.pub_datetime(a)
        pub_rfc = email.utils.format_datetime(dt)
        title = _xml_escape(a.get("title"))
        author_byline = a.get("author") or "경인기독교신문 편집국"
        author = _xml_escape(f"{seo_kit.EMAIL} ({author_byline})")
        section = _xml_escape(a.get("section") or "뉴스")
        desc_html = _rss_body_html(a).replace("]]>", "]]]]><![CDATA[>")
        enclosure = ""
        img = (a.get("image") or "").strip()
        if img:
            img_url = f"{seo_kit.SITE_URL}/{img.lstrip('/')}"
            mime = "image/png" if img.lower().endswith(".png") else "image/jpeg"
            length = 0
            local = base / img.lstrip("/")
            try:
                if local.exists():
                    length = local.stat().st_size
            except OSError:
                length = 0
            enclosure = f'\n      <enclosure url="{_xml_escape(img_url)}" type="{mime}" length="{length}" />'
        items.append(
            "    <item>\n"
            f"      <title>{title}</title>\n"
            f"      <link>{_xml_escape(url)}</link>\n"
            f'      <guid isPermaLink="true">{_xml_escape(url)}</guid>\n'
            f"      <pubDate>{pub_rfc}</pubDate>\n"
            f"      <category>{section}</category>\n"
            f"      <author>{author}</author>\n"
            f"      <description><![CDATA[{desc_html}]]></description>{enclosure}\n"
            "    </item>"
        )
    now_rfc = email.utils.format_datetime(now)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{_xml_escape(seo_kit.SITE_NAME)} (smallact.kr)</title>\n"
        f"    <link>{seo_kit.SITE_URL}/</link>\n"
        f'    <atom:link href="{seo_kit.SITE_URL}/rss.xml" rel="self" type="application/rss+xml" />\n'
        "    <description>솔로몬의 지혜로 본질을 보고, 진실과 공의를 전하며, 독자에게 힘과 희망과 위로를 전하는 건강한 기독교 언론</description>\n"
        "    <language>ko</language>\n"
        f"    <lastBuildDate>{now_rfc}</lastBuildDate>\n"
        "    <image>\n"
        f"      <url>{seo_kit.DEFAULT_OG_IMAGE}</url>\n"
        f"      <title>{_xml_escape(seo_kit.SITE_NAME)}</title>\n"
        f"      <link>{seo_kit.SITE_URL}/</link>\n"
        "    </image>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )


def build_robots() -> str:
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /data/pending_articles.json\n"
        f"Sitemap: {seo_kit.SITE_URL}/sitemap.xml\n"
        f"Sitemap: {seo_kit.SITE_URL}/news-sitemap.xml\n"
    )


def _validate_xml(text: str, label: str) -> None:
    try:
        ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as exc:
        raise RuntimeError(f"{label} XML 형식 오류: {exc}") from exc


def build_feeds(base_dir=None, now: datetime.datetime = None, run_articles: bool = True) -> dict:
    base = pathlib.Path(base_dir or HERE)
    if now is None:
        now = datetime.datetime.now(seo_kit.KST).replace(microsecond=0)
    if run_articles:
        try:
            import build_articles  # 같은 폴더의 기존 기사 생성기
            if hasattr(build_articles, "build_articles"):
                build_articles.build_articles()
                print("[기사 페이지] build_articles.build_articles() 완료")
        except Exception as exc:  # 기사 생성기가 없거나 실패하면 피드는 계속 만든다
            print(f"[알림] build_articles 자동 실행을 건너뜁니다: {exc}")

    import generate_hubs
    hub_stats = generate_hubs.build_hubs(base, now=now)
    print("[허브] " + ", ".join(f"{k}={v}" for k, v in hub_stats.items()))

    # 홈의 정적 링크 블록(최신 30건·섹션·지역·주제)도 매번 최신으로 맞춘다(여러 번 실행해도 안전)
    try:
        import update_home_static
        if (base / "index.html").exists():
            update_home_static.update_home(base)
    except Exception as exc:
        print(f"[알림] 홈 정적 링크 갱신을 건너뜁니다: {exc}")

    articles = seo_kit.load_articles(base)
    sitemap = build_sitemap(base, articles)
    news = build_news_sitemap(articles, now)
    rss = build_rss(base, articles, now)
    robots = build_robots()
    _validate_xml(sitemap, "sitemap.xml")
    _validate_xml(news, "news-sitemap.xml")
    _validate_xml(rss, "rss.xml")
    _write(base / "sitemap.xml", sitemap)
    _write(base / "news-sitemap.xml", news)
    _write(base / "rss.xml", rss)
    _write(base / "robots.txt", robots)
    news_count = news.count("<url>")
    return {
        "articles": len(articles),
        "sitemap_urls": sitemap.count("<loc>"),
        "news_urls": news_count,
        "rss_items": rss.count("<item>"),
    }


def run_all():
    """기존 호출부(publish_article.py, kicn_server.py) 호환용 — 기사·허브·홈 링크·피드를 한 번에 갱신."""
    return build_feeds(run_articles=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="smallact.kr 피드 생성기(개선판)")
    parser.add_argument("--base", default=str(HERE), help="사이트 루트 폴더")
    parser.add_argument("--skip-articles", action="store_true", help="build_articles 재실행을 건너뜀")
    args = parser.parse_args(argv)
    stats = build_feeds(args.base, run_articles=not args.skip_articles)
    print("[피드 생성 완료] " + ", ".join(f"{k}={v}" for k, v in stats.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
