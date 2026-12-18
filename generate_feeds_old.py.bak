# -*- coding: utf-8 -*-
import datetime
import email.utils
import json
import pathlib
import xml.sax.saxutils as saxutils
import zipfile

from build_articles import build_articles

WEB_DIR = pathlib.Path(r"D:\kicn_ai_newsroom\website_kicn_kr")
ARTICLES_FILE = WEB_DIR / "data" / "articles.json"
RSS_FILE = WEB_DIR / "rss.xml"
SITEMAP_FILE = WEB_DIR / "sitemap.xml"
NEWS_SITEMAP_FILE = WEB_DIR / "news-sitemap.xml"
ROBOTS_FILE = WEB_DIR / "robots.txt"
SITE_URL = "https://smallact.kr"

# 1. 기사별 정적 HTML(article/<ID>.html) 자동 생성 (사진 크기 자동 계산 포함)
built_reports = build_articles()

articles = json.loads(ARTICLES_FILE.read_text(encoding="utf-8"))
kst = datetime.timezone(datetime.timedelta(hours=9))
today_kst = datetime.datetime.now(kst).date()
cutoff_48h = (today_kst - datetime.timedelta(days=1)).isoformat()
latest_date = max((a.get("date", "") for a in articles if a.get("date")), default=today_kst.isoformat())
now_rfc = email.utils.format_datetime(datetime.datetime.now(kst))

items_xml = []
url_entries = [
    f"  <url><loc>{SITE_URL}/</loc><lastmod>{latest_date}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>"
]
news_entries = []

for a in articles:
    aid = a.get("id", "")
    article_url = f"{SITE_URL}/article/{aid}.html"
    title = saxutils.escape(a.get("title", ""))
    subtitle = a.get("subtitle", "")
    lead = a.get("lead", "")
    desc_text = f"{subtitle} — {lead}" if subtitle and lead else (subtitle or lead)
    desc = saxutils.escape(desc_text)
    author = saxutils.escape(a.get("author", "경인기독교신문 편집국"))
    section = saxutils.escape(a.get("section", "뉴스"))
    date_str = a.get("date", today_kst.isoformat())

    url_entries.append(
        f"  <url><loc>{saxutils.escape(article_url)}</loc><lastmod>{saxutils.escape(date_str)}</lastmod><changefreq>monthly</changefreq><priority>0.8</priority></url>"
    )

    if date_str >= cutoff_48h:
        news_entries.append(
            f"""  <url>
    <loc>{saxutils.escape(article_url)}</loc>
    <news:news>
      <news:publication>
        <news:name>경인기독교신문 smallact</news:name>
        <news:language>ko</news:language>
      </news:publication>
      <news:publication_date>{saxutils.escape(date_str)}</news:publication_date>
      <news:title>{title}</news:title>
    </news:news>
  </url>"""
        )

    try:
        dt = datetime.datetime.strptime(date_str, "%Y-%m-%d").replace(hour=6, minute=0, tzinfo=kst)
    except Exception:
        dt = datetime.datetime.now(kst)
    pub_rfc = email.utils.format_datetime(dt)
    img = a.get("image", "")
    enclosure = ""
    if img:
        img_url = f"{SITE_URL}/{img.lstrip('/')}"
        mime = "image/png" if img.lower().endswith(".png") else "image/jpeg"
        enclosure = f'\n      <enclosure url="{saxutils.escape(img_url)}" type="{mime}" length="0" />'

    items_xml.append(
        f"""    <item>
      <title>{title}</title>
      <link>{saxutils.escape(article_url)}</link>
      <guid isPermaLink="true">{saxutils.escape(article_url)}</guid>
      <pubDate>{pub_rfc}</pubDate>
      <category>{section}</category>
      <author>kwon5jun61@gmail.com ({author})</author>
      <description>{desc}</description>{enclosure}
    </item>"""
    )

rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>경인기독교신문 smallact (smallact.kr)</title>
    <link>{SITE_URL}/</link>
    <atom:link href="{SITE_URL}/rss.xml" rel="self" type="application/rss+xml" />
    <description>솔로몬의 지혜로 본질을 보고, 진실과 공의를 전하며, 독자에게 힘과 희망과 위로를 전하는 건강한 기독교 언론</description>
    <language>ko</language>
    <lastBuildDate>{now_rfc}</lastBuildDate>
    <image>
      <url>{SITE_URL}/assets/ci/og_smallact_cover.jpg</url>
      <title>경인기독교신문 smallact</title>
      <link>{SITE_URL}/</link>
    </image>
{chr(10).join(items_xml)}
  </channel>
</rss>
"""

RSS_FILE.write_text(rss_xml, encoding="utf-8")

sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{chr(10).join(url_entries)}
</urlset>
"""
SITEMAP_FILE.write_text(sitemap_xml, encoding="utf-8")

news_sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
{chr(10).join(news_entries)}
</urlset>
"""
NEWS_SITEMAP_FILE.write_text(news_sitemap_xml, encoding="utf-8")

ROBOTS_FILE.write_text(
    f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\nSitemap: {SITE_URL}/news-sitemap.xml\n",
    encoding="utf-8",
)

# Add RSS autodiscovery link to index.html if not already present
idx_file = WEB_DIR / "index.html"
html = idx_file.read_text(encoding="utf-8")
rss_tag = '  <link rel="alternate" type="application/rss+xml" title="경인기독교신문 smallact RSS" href="https://smallact.kr/rss.xml" />\n'
if 'rss.xml' not in html and '</head>' in html:
    html = html.replace('</head>', rss_tag + '</head>', 1)
    idx_file.write_text(html, encoding="utf-8")

# Rebuild Desktop ZIP (excluding .py, .bat, .desk_auth, and templates/)
dz = pathlib.Path(r"C:\Users\user\Desktop\경인기독교신문_smallact_업무함\로고_및_배포자료\smallact_kr_홈페이지_업로드용.zip")
dz.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(dz, "w", zipfile.ZIP_DEFLATED) as zf:
    for p in WEB_DIR.rglob("*"):
        if p.is_dir():
            continue
        rel = p.relative_to(WEB_DIR).as_posix()
        if rel.endswith((".py", ".bat")) or ".desk_auth" in rel or rel.startswith(("templates/", "__pycache__/")):
            continue
        zf.write(p, rel)

print(
    f"FEEDS_AND_PAGES_READY: pages={len(built_reports)}, sitemap_urls={len(url_entries)}, "
    f"news_urls={len(news_entries)}, rss_items={len(items_xml)}, zip={dz.stat().st_size}B"
)
