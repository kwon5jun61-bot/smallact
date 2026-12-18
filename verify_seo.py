# -*- coding: utf-8 -*-
"""
smallact.kr SEO 자체 점검 스크립트.

배포 전에 사이트 루트에서 실행해 주세요:
    python verify_seo.py
    python verify_seo.py --base "D:\\kicn_ai_newsroom\\website_kicn_kr"

기사 51건(또는 data/articles.json 의 전체)과 홈·허브 페이지·사이트맵·뉴스 사이트맵·RSS·robots.txt를
읽어서 항목별 PASS/FAIL/WARN 을 표로 보고합니다. FAIL 이 있으면 종료코드 1.
"""
from __future__ import annotations

import argparse
import datetime
import html as html_lib
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

import seo_kit

HERE = pathlib.Path(__file__).resolve().parent


class Report:
    def __init__(self):
        self.rows = []
        self.counts = {"PASS": 0, "FAIL": 0, "WARN": 0}

    def add(self, status: str, item: str, detail: str = ""):
        self.rows.append((status, item, detail))
        self.counts[status] = self.counts.get(status, 0) + 1

    def ok(self, item, detail=""):
        self.add("PASS", item, detail)

    def fail(self, item, detail=""):
        self.add("FAIL", item, detail)

    def warn(self, item, detail=""):
        self.add("WARN", item, detail)

    def summary(self) -> str:
        return "PASS {PASS} / FAIL {FAIL} / WARN {WARN}".format(**self.counts)


def _jsonld_nodes(html_text: str) -> list:
    nodes = []
    for m in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html_text, re.S):
        try:
            data = json.loads(m.group(1).strip())
        except Exception:
            continue
        if isinstance(data, dict) and "@graph" in data and isinstance(data["@graph"], list):
            nodes.extend(data["@graph"])
        elif isinstance(data, list):
            nodes.extend(data)
        else:
            nodes.append(data)
    return nodes


def _find_node(nodes, type_name: str):
    for n in nodes:
        if isinstance(n, dict) and n.get("@type") == type_name:
            return n
    return None


def _meta(html_text: str, name: str):
    m = re.search(r'<meta\s+name=["\']' + re.escape(name) + r'["\']\s+content=["\'](.*?)["\']', html_text, re.S | re.I)
    return m.group(1) if m else None


def _prop(html_text: str, prop: str):
    m = re.search(r'<meta\s+property=["\']' + re.escape(prop) + r'["\']\s+content=["\'](.*?)["\']', html_text, re.S | re.I)
    return m.group(1) if m else None


def _canonical(html_text: str):
    m = re.search(r'<link\s+[^>]*rel=["\']canonical["\'][^>]*href=["\'](.*?)["\']', html_text, re.I)
    if not m:
        m = re.search(r'<link\s+[^>]*href=["\'](.*?)["\'][^>]*rel=["\']canonical["\']', html_text, re.I)
    return m.group(1) if m else None


def _img_tags(html_text: str) -> list:
    return re.findall(r"<img\b[^>]*>", html_text, re.I)


def check_site(base: pathlib.Path, now: datetime.datetime) -> Report:
    rep = Report()
    articles = seo_kit.load_articles(base)
    ids = [a.get("id") for a in articles if a.get("id")]
    rep.ok("기사 데이터", f"{len(articles)}건 (data/articles.json)")

    def fail_count(label: str, problems: list, total: int):
        if problems:
            sample = "; ".join(problems[:5])
            more = f" …외 {len(problems) - 5}건" if len(problems) > 5 else ""
            rep.fail(label, f"{len(problems)}/{total}건 문제 — {sample}{more}")
        else:
            rep.ok(label, f"{total}/{total}건")

    # ---------------- 기사 페이지 ----------------
    missing, h1_bad, title_bad, desc_bad, canon_bad, og_bad = [], [], [], [], [], []
    robots_bad, json_bad, na_bad, bc_bad, rel_bad, sec_bad, img_alt_bad, leftover = [], [], [], [], [], [], [], []
    date_no_time, pub_logo_bad, author_no_url, kw_empty = [], [], [], []
    for a in articles:
        aid = a.get("id")
        path = base / "article" / f"{aid}.html"
        if not path.exists():
            missing.append(aid)
            continue
        h = path.read_text(encoding="utf-8")
        url = seo_kit.article_url(aid)
        if "{{" in h and "}}" in h and "{{" in re.sub(r"<script>.*?</script>", "", h, flags=re.S):
            leftover.append(aid)
        if len(re.findall(r"<h1\b", h, re.I)) != 1:
            h1_bad.append(aid)
        tm = re.search(r"<title>(.*?)</title>", h, re.S)
        if not tm or "경인기독교신문 smallact" not in tm.group(1):
            title_bad.append(aid)
        desc = html_lib.unescape(_meta(h, "description") or "")
        if not (40 <= len(desc) <= 160) or not re.search(r"[.!?\"'”’다요…]\s*$", desc):
            desc_bad.append(f"{aid}:{len(desc)}자:{desc[-12:]}")
        if _canonical(h) != url:
            canon_bad.append(aid)
        og_img = _prop(h, "og:image") or ""
        if _prop(h, "og:url") != url or not og_img.startswith("https://"):
            og_bad.append(aid)
        if 'name="robots"' not in h or "max-image-preview:large" not in h:
            robots_bad.append(aid)
        nodes = _jsonld_nodes(h)
        if not nodes:
            json_bad.append(aid + ":JSON-LD 없음")
            continue
        na = _find_node(nodes, "NewsArticle")
        if not na:
            json_bad.append(aid + ":NewsArticle 없음")
        else:
            if not na.get("headline") or not na.get("description") or not na.get("articleSection") or not na.get("keywords") or not na.get("url"):
                json_bad.append(aid + ":필드 누락")
            if na.get("url") != url or (na.get("mainEntityOfPage") or {}).get("@id") != url:
                json_bad.append(aid + ":url 불일치")
            dp = str(na.get("datePublished") or "")
            if "T" not in dp or "+09:00" not in dp:
                date_no_time.append(aid)
            author = na.get("author")
            if not isinstance(author, dict) or not author.get("name") or not author.get("url"):
                author_no_url.append(aid)
            pub = na.get("publisher") or {}
            logo = pub.get("logo") if isinstance(pub, dict) else None
            if not logo or not logo.get("url") or (logo.get("width") or 999) > 600 or (logo.get("height") or 999) > 60:
                pub_logo_bad.append(aid)
            img = na.get("image") or []
            if not img:
                json_bad.append(aid + ":image 없음")
            if not na.get("inLanguage"):
                kw_empty.append(aid)
        bc = _find_node(nodes, "BreadcrumbList")
        if not bc or len(bc.get("itemListElement") or []) < 3:
            bc_bad.append(aid)
        if "관련기사" not in h:
            rel_bad.append(aid)
        else:
            block = h[h.find("관련기사"):]
            if len(re.findall(r'href="[^"]*article/[^"]+\.html"', block)) < 3:
                rel_bad.append(aid + ":링크<3")
        if f'href="{seo_kit.section_url(a.get("section") or "", base)}"' not in h:
            sec_bad.append(aid)
        for tag in _img_tags(h):
            if not re.search(r'alt=["\']\s*[^"\']+["\']', tag):
                img_alt_bad.append(aid)
                break

    n = len(articles)
    fail_count("기사 파일 존재", missing, n)
    fail_count("기사 <h1> 1개", h1_bad, n)
    fail_count("기사 <title> 형식", title_bad, n)
    fail_count("meta description(문장 끝·길이)", desc_bad, n)
    fail_count("canonical", canon_bad, n)
    fail_count("og:url·og:image", og_bad, n)
    fail_count("max-image-preview:large", robots_bad, n)
    fail_count("NewsArticle JSON-LD 필수 필드", json_bad, n)
    fail_count("datePublished 시간대(+09:00)", date_no_time, n)
    fail_count("author.name·author.url", author_no_url, n)
    fail_count("publisher.logo 600x60 이하", pub_logo_bad, n)
    fail_count("inLanguage", kw_empty, n)
    fail_count("BreadcrumbList(3단계)", bc_bad, n)
    fail_count("관련기사 링크 3개 이상", rel_bad, n)
    fail_count("섹션 허브 링크", sec_bad, n)
    fail_count("이미지 alt", img_alt_bad, n)
    fail_count("채우지 못한 {{자리표시}} 없음", leftover, n)

    # ---------------- 홈 ----------------
    home = base / "index.html"
    if not home.exists():
        rep.fail("홈 index.html", "파일 없음")
    else:
        h = home.read_text(encoding="utf-8")
        if "max-image-preview:large" in h:
            rep.ok("홈 max-image-preview:large")
        else:
            rep.fail("홈 max-image-preview:large", "없음")
        nodes = _jsonld_nodes(h)
        org = _find_node(nodes, "Organization")
        site = _find_node(nodes, "WebSite")
        if org and site:
            rep.ok("홈 Organization·WebSite JSON-LD")
        else:
            rep.fail("홈 Organization·WebSite JSON-LD", "없음")
        if "SEO_STATIC_LINKS_START" in h:
            rep.ok("홈 정적 링크 블록(마커)")
        else:
            rep.fail("홈 정적 링크 블록(마커)", "SEO_STATIC_LINKS_START 없음")
        static_article_links = len(re.findall(r'href="/article/[^"]+\.html"', h))
        if static_article_links >= min(20, n):
            rep.ok("홈 원본 HTML의 기사 링크", f"{static_article_links}개")
        else:
            rep.fail("홈 원본 HTML의 기사 링크", f"{static_article_links}개(20개 이상 필요)")
        if any(f'href="/section/{s["slug"]}"' in h or f'href="/section/{s["slug"]}.html"' in h for s in seo_kit.load_sections(base)):
            rep.ok("홈 섹션 허브 링크")
        else:
            rep.fail("홈 섹션 허브 링크", "없음")
        if 'name="google-site-verification"' in h or 'name="naver-site-verification"' in h:
            rep.ok("홈 소유확인 메타 태그", "구글/네이버 중 1개 이상")
        else:
            rep.warn("홈 소유확인 메타 태그", "아직 없음 — data/seo-verification.json 에 코드를 넣고 update_home_static.py 재실행")

    # ---------------- 허브 ----------------
    def check_hub_file(path: pathlib.Path, allowed_canonicals=None):
        if not path.exists():
            rep.fail("허브 파일", f"{path.relative_to(base)} 없음")
            return
        h = path.read_text(encoding="utf-8")
        ok = bool(re.search(r"<title>.+?</title>", h, re.S)) and len(re.findall(r"<h1\b", h, re.I)) == 1 and bool(_canonical(h)) and "{{" not in h
        if not ok:
            rep.fail("허브 페이지 형식", str(path.relative_to(base)))

    needed = [base / "section" / "index.html", base / "region" / "index.html", base / "topic" / "index.html",
              base / "author" / "index.html", base / "archive.html", base / "about.html", base / "contact.html"]
    for s in seo_kit.load_sections(base):
        needed.append(base / "section" / f'{s["slug"]}.html')
    reg_cfg = seo_kit.load_regions(base)
    for r in reg_cfg.get("regions") or []:
        kws = r.get("keywords") or []
        cnt = sum(1 for a in articles if any(k and k in " ".join([a.get("title") or "", a.get("subtitle") or "", a.get("lead") or "", a.get("badge") or ""]) for k in kws))
        if cnt >= int(reg_cfg.get("min_articles") or 2):
            needed.append(base / "region" / f'{r["slug"]}.html')
    top_cfg = seo_kit.load_topics(base)
    for t in top_cfg.get("topics") or []:
        kws = t.get("keywords") or []
        cnt = sum(1 for a in articles if any(k and k in " ".join([a.get("title") or "", a.get("subtitle") or "", a.get("lead") or "", a.get("badge") or ""]) for k in kws))
        if cnt >= int(top_cfg.get("min_articles") or 3):
            needed.append(base / "topic" / f'{t["slug"]}.html')
    for by in {(a.get("author") or "경인기독교신문 편집국").strip() for a in articles}:
        needed.append(base / "author" / f"{seo_kit.author_slug(by)}.html")
    hub_missing = [str(p.relative_to(base)) for p in needed if not p.exists()]
    if hub_missing:
        rep.fail("허브 페이지 파일", f"{len(hub_missing)}개 없음 — {', '.join(hub_missing[:5])}")
    else:
        rep.ok("허브 페이지 파일", f"{len(needed)}개 존재")
    hub_bad = []
    for p in needed:
        if not p.exists():
            continue
        h = p.read_text(encoding="utf-8")
        nodes = _jsonld_nodes(h)
        if not re.search(r"<title>.+?</title>", h, re.S) or len(re.findall(r"<h1\b", h, re.I)) != 1 or not _canonical(h) or "{{" in h or not nodes:
            hub_bad.append(str(p.relative_to(base)))
    if hub_bad:
        rep.fail("허브 페이지 기본 형식(title·h1·canonical)", f"{len(hub_bad)}개 — {', '.join(hub_bad[:5])}")
    else:
        rep.ok("허브 페이지 기본 형식(title·h1·canonical)")

    # ---------------- sitemap.xml ----------------
    sm_path = base / "sitemap.xml"
    if not sm_path.exists():
        rep.fail("sitemap.xml", "없음")
    else:
        try:
            root = ET.fromstring(sm_path.read_text(encoding="utf-8").encode("utf-8"))
            ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locs = [el.text for el in root.findall(".//s:loc", ns)]
            dup = len(locs) - len(set(locs))
            missing_art = [aid for aid in ids if seo_kit.article_url(aid) not in locs]
            need_hub = [seo_kit.SITE_URL + "/archive.html", seo_kit.SITE_URL + "/section/"]
            missing_hub = [u for u in need_hub if u not in locs]
            if dup or missing_art or missing_hub:
                rep.fail("sitemap.xml 내용", f"중복 {dup} / 빠진 기사 {len(missing_art)} / 빠진 허브 {len(missing_hub)}")
            else:
                rep.ok("sitemap.xml 내용", f"URL {len(locs)}개 (기사 {len(ids)} 포함)")
        except Exception as exc:
            rep.fail("sitemap.xml 형식", str(exc))

    # ---------------- news-sitemap.xml ----------------
    nsm_path = base / "news-sitemap.xml"
    if not nsm_path.exists():
        rep.fail("news-sitemap.xml", "없음")
    else:
        try:
            root = ET.fromstring(nsm_path.read_text(encoding="utf-8").encode("utf-8"))
            ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "n": "http://www.google.com/schemas/sitemap-news/0.9"}
            urls = root.findall("s:url", ns)
            bad_date = []
            old = []
            name_bad = 0
            cutoff = now - datetime.timedelta(hours=48, minutes=5)
            for u in urls:
                pd = u.findtext(".//n:publication_date", default="", namespaces=ns)
                if "T" not in pd or "+09:00" not in pd:
                    bad_date.append(pd)
                else:
                    try:
                        dt = datetime.datetime.fromisoformat(pd)
                        if dt < cutoff:
                            old.append(pd)
                    except ValueError:
                        bad_date.append(pd)
                nm = u.findtext(".//n:name", default="", namespaces=ns)
                if nm != seo_kit.ORG_NAME:
                    name_bad += 1
            problems = []
            if bad_date:
                problems.append(f"발행일 형식 {len(bad_date)}건")
            if old:
                problems.append(f"48시간 초과 {len(old)}건({old[0]})")
            if len(urls) > 1000:
                problems.append("1000건 초과")
            if name_bad:
                problems.append(f"news:name 불일치 {name_bad}건")
            if problems:
                rep.fail("news-sitemap.xml 규격", "; ".join(problems))
            else:
                rep.ok("news-sitemap.xml 규격", f"최근 48시간 기사 {len(urls)}건")
        except Exception as exc:
            rep.fail("news-sitemap.xml 형식", str(exc))

    # ---------------- rss.xml ----------------
    rss_path = base / "rss.xml"
    if not rss_path.exists():
        rep.fail("rss.xml", "없음")
    else:
        try:
            root = ET.fromstring(rss_path.read_text(encoding="utf-8").encode("utf-8"))
            items = root.findall("./channel/item")
            links = [it.findtext("link") or "" for it in items]
            bad_link = [l for l in links if not l.startswith(seo_kit.SITE_URL + "/article/")]
            short_desc = 0
            full_ok = 0
            by_id = {a.get("id"): a for a in articles}
            for it in items:
                link = it.findtext("link") or ""
                aid = link.rsplit("/", 1)[-1].replace(".html", "")
                desc = it.findtext("description") or ""
                a = by_id.get(aid) or {}
                tail = ""
                for para in reversed(a.get("body") or []):
                    if isinstance(para, str) and len(para.strip()) > 15:
                        tail = para.strip()[:14]
                        break
                import html as _html
                plain = re.sub(r"<[^>]+>", "", _html.unescape(desc))
                if len(plain) >= 300 and (not tail or tail in plain):
                    full_ok += 1
                else:
                    short_desc += 1
            pubs = [it.findtext("pubDate") or "" for it in items]
            guid_bad = sum(1 for it in items if (it.find("guid") is not None and it.find("guid").get("isPermaLink") != "true"))
            problems = []
            if len(items) != len(articles):
                problems.append(f"item {len(items)}건≠기사 {len(articles)}건")
            if bad_link:
                problems.append(f"기사 밖 link {len(bad_link)}건")
            if short_desc:
                problems.append(f"본문 전체 미포함 {short_desc}건")
            if guid_bad:
                problems.append(f"guid isPermaLink 아님 {guid_bad}건")
            if len(set(pubs)) <= 1 and len(items) > 1:
                problems.append("pubDate 시각이 모두 같음")
            if problems:
                rep.fail("rss.xml 규격", "; ".join(problems))
            else:
                rep.ok("rss.xml 규격", f"item {len(items)}건 · 본문 전체 포함 {full_ok}건 · 서로 다른 pubDate {len(set(pubs))}개")
        except Exception as exc:
            rep.fail("rss.xml 형식", str(exc))

    # ---------------- robots.txt ----------------
    rb_path = base / "robots.txt"
    if not rb_path.exists():
        rep.fail("robots.txt", "없음")
    else:
        raw = rb_path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        problems = []
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append("BOM 있음")
        if "Allow: /" not in text or "User-agent: *" not in text:
            problems.append("Allow/User-agent 없음")
        if "Sitemap:" not in text:
            problems.append("Sitemap 없음")
        if "pending_articles.json" not in text:
            problems.append("pending_articles.json 차단 없음")
        if problems:
            rep.fail("robots.txt", "; ".join(problems))
        else:
            rep.ok("robots.txt")
    return rep


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="smallact.kr SEO 자체 점검")
    parser.add_argument("--base", default=str(HERE))
    parser.add_argument("--now", default=None, help="기준 시각(ISO, 기본: 현재 한국시간)")
    parser.add_argument("--no-fail-exit", action="store_true")
    args = parser.parse_args(argv)
    base = pathlib.Path(args.base).resolve()
    if args.now:
        now = datetime.datetime.fromisoformat(args.now)
        if now.tzinfo is None:
            now = now.replace(tzinfo=seo_kit.KST)
    else:
        now = datetime.datetime.now(seo_kit.KST).replace(microsecond=0)
    rep = check_site(base, now)
    print(f"== smallact.kr SEO 자체 점검 ({now.isoformat(timespec='minutes')}) ==")
    for status, item, detail in rep.rows:
        print(f"[{status}] {item}" + (f" — {detail}" if detail else ""))
    print("-" * 60)
    print("결과: " + rep.summary())
    if rep.counts["FAIL"] and not args.no_fail_exit:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
