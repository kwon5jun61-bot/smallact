# -*- coding: utf-8 -*-
"""
smallact.kr 허브 페이지 생성기.

만드는 페이지(모두 정적 HTML, 기존 기사 글자는 그대로 두고 목록만 만듦):
  /section/index.html, /section/<slug>.html   (섹션 11개)
  /region/index.html,  /region/<slug>.html    (지역: 인천·경기·서울)
  /topic/index.html,   /topic/<slug>.html     (주제)
  /author/index.html,  /author/<slug>.html    (기사 데이터의 author 표기별)
  /archive.html                               (전체 기사 목록)
  /about.html, /contact.html                  (신문사 소개·연락처 — 템플릿 복사)

사용법(사이트 루트에서):
    python generate_hubs.py
    python generate_hubs.py --base "D:\\kicn_ai_newsroom\\website_kicn_kr"
"""
from __future__ import annotations

import argparse
import datetime
import html
import pathlib
import re
import sys

import seo_kit

HERE = pathlib.Path(__file__).resolve().parent


def _read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def _write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def _sort_key(a):
    return ((a.get("date") or ""), (a.get("id") or ""))


def _match_text(a: dict) -> str:
    return " ".join([
        a.get("title") or "", a.get("subtitle") or "",
        a.get("lead") or "", a.get("badge") or "",
    ])


def _matches(text: str, keywords: list) -> bool:
    return any(k and k in text for k in (keywords or []))


def _article_items_html(articles: list) -> str:
    lis = []
    for a in articles:
        dt = seo_kit.pub_datetime(a)
        lis.append(
            "<li>"
            f'<h2><a href="/article/{seo_kit.esc(a.get("id"))}.html">{seo_kit.esc(a.get("title"))}</a></h2>'
            f'<p class="item-meta"><time datetime="{seo_kit.esc(seo_kit.iso_datetime(dt))}">'
            f'{seo_kit.esc(a.get("date"))}</time> · {seo_kit.esc(a.get("section"))} · '
            f'{seo_kit.esc(a.get("author"))}</p>'
            "</li>"
        )
    return '<ul class="item-list">' + "".join(lis) + "</ul>"


def _archive_list_html(articles: list) -> str:
    groups = {}
    for a in articles:
        groups.setdefault(a.get("date") or "날짜 없음", []).append(a)
    parts = []
    for date_s in sorted(groups.keys(), reverse=True):
        parts.append(f'<h2 class="date-head">{seo_kit.esc(date_s)}</h2>')
        lis = "".join(
            f'<li><h2><a href="/article/{seo_kit.esc(a.get("id"))}.html">{seo_kit.esc(a.get("title"))}</a></h2>'
            f'<p class="item-meta">{seo_kit.esc(a.get("section"))} · {seo_kit.esc(a.get("author"))}</p></li>'
            for a in groups[date_s]
        )
        parts.append(f'<ul class="item-list">{lis}</ul>')
    return "".join(parts)


def _crumb_html(parts: list) -> str:
    """parts: [(이름, 주소 또는 None), ...] 마지막은 현재 페이지."""
    out = []
    for i, (name, href) in enumerate(parts):
        if i == len(parts) - 1 or not href:
            out.append(f"<span>{html.escape(name)}</span>")
        else:
            out.append(f'<a href="{html.escape(href, quote=True)}">{html.escape(name)}</a>')
    return " › ".join(out)


def _hub_links_html(base_dir, here_key: str = None) -> str:
    links = [("홈", "/", "home")]
    links.append(("섹션별 뉴스", "/section/", "section-index"))
    for s in seo_kit.load_sections(base_dir):
        links.append((s["name"], f'/section/{s["slug"]}.html', f'section:{s["slug"]}'))
    links.append(("지역별 뉴스", "/region/", "region-index"))
    for r in seo_kit.load_regions(base_dir).get("regions") or []:
        links.append((f'{r["name"]} 지역', f'/region/{r["slug"]}.html', f'region:{r["slug"]}'))
    links.append(("주제별 뉴스", "/topic/", "topic-index"))
    for t in seo_kit.load_topics(base_dir).get("topics") or []:
        links.append((t["name"], f'/topic/{t["slug"]}.html', f'topic:{t["slug"]}'))
    links.append(("기자별 기사", "/author/", "author-index"))
    links.append(("전체 기사 목록", "/archive.html", "archive"))
    links.append(("신문사 소개", "/about.html", "about"))
    links.append(("제보·문의", "/contact.html", "contact"))
    out = []
    for name, href, key in links:
        cls = ' class="here"' if key and key == here_key else ""
        out.append(f'<a href="{html.escape(href, quote=True)}"{cls}>{html.escape(name)}</a>')
    return "".join(out)


def _render_hub_page(template: str, *, canonical_url: str, page_title: str, meta_description: str,
                     h1: str, intro: str, list_html: str, crumb_parts: list,
                     jsonld_list: list, base_dir, here_key: str = None) -> str:
    mapping = {
        "PAGE_TITLE": html.escape(page_title),
        "META_DESCRIPTION": html.escape(meta_description),
        "CANONICAL_URL": html.escape(canonical_url),
        "H1": html.escape(h1),
        "INTRO": html.escape(intro),
        "LIST_HTML": list_html,
        "BREADCRUMB_HTML": _crumb_html(crumb_parts),
        "HUB_LINKS": _hub_links_html(base_dir, here_key),
        "JSON_LD": seo_kit.jsonld_script(jsonld_list),
    }
    out = seo_kit.render_template(template, mapping)
    leftover = re.findall(r"\{\{[A-Z0-9_]+\}\}", out)
    if leftover:
        raise RuntimeError(f"허브 템플릿에 채우지 못한 자리표시가 있습니다: {sorted(set(leftover))}")
    return out


def build_hubs(base_dir=None, now: datetime.datetime = None) -> dict:
    base = pathlib.Path(base_dir or HERE)
    templates = base / "templates"
    hub_tpl = _read(templates / "hub.html")
    articles = seo_kit.load_articles(base)
    articles_sorted = sorted(articles, key=_sort_key, reverse=True)
    stats = {}

    # ---- 섹션 ----
    sections = seo_kit.load_sections(base)
    by_section = {}
    for s in sections:
        by_section[s["name"]] = [a for a in articles_sorted if (a.get("section") or "") == s["name"]]
    # 데이터에 있으나 sections.json에 없는 섹션도 페이지 생성
    for a in articles_sorted:
        sec = a.get("section") or ""
        if sec and sec not in by_section:
            by_section[sec] = [x for x in articles_sorted if (x.get("section") or "") == sec]
            sections = sections + [{"name": sec, "slug": seo_kit.section_slug(sec, base), "desc": f"{sec} 섹션 기사"}]

    sec_counts = {s["name"]: len(by_section.get(s["name"], [])) for s in sections}
    sec_items = [(f'{s["name"]} ({sec_counts[s["name"]]}건)', f'/section/{s["slug"]}.html') for s in sections]
    index_url = f"{seo_kit.SITE_URL}/section/"
    index_title = "섹션별 뉴스 — 경인기독교신문 smallact"
    index_desc = f"경인기독교신문 smallact 섹션별 기사 목록 — {len(sections)}개 섹션."
    list_html = (
        '<ul class="item-list">'
        + "".join(
            f'<li><h2><a href="/section/{seo_kit.esc(s["slug"])}.html">{seo_kit.esc(s["name"])}</a></h2>'
            f'<p class="item-meta">기사 {sec_counts[s["name"]]}건</p></li>'
            for s in sections
        )
        + "</ul>"
    )
    _write(base / "section" / "index.html", _render_hub_page(
        hub_tpl, canonical_url=index_url, page_title=index_title, meta_description=index_desc,
        h1="섹션별 뉴스", intro=f"경인기독교신문 smallact의 섹션 {len(sections)}개를 모았습니다.",
        list_html=list_html, crumb_parts=[("홈", "/"), ("섹션별 뉴스", None)],
        jsonld_list=[
            seo_kit.collection_jsonld(index_title, index_desc, index_url, sec_items),
            seo_kit.hub_breadcrumb_jsonld("섹션별 뉴스", index_url),
        ],
        base_dir=base, here_key="section-index",
    ))
    for s in sections:
        items = by_section.get(s["name"], [])
        url = f'{seo_kit.SITE_URL}/section/{s["slug"]}.html'
        title = f'{s["name"]} 뉴스 — 경인기독교신문 smallact'
        desc = f'경인기독교신문 {s["name"]} 섹션 기사 {len(items)}건을 모았습니다. 인천·경기 지역과 한국 교회·가톨릭계 소식.'
        _write(base / "section" / f'{s["slug"]}.html', _render_hub_page(
            hub_tpl, canonical_url=url, page_title=title, meta_description=desc,
            h1=f'{s["name"]} 뉴스',
            intro=f'{s["name"]} 섹션 기사 {len(items)}건입니다. 제목을 누르면 기사로 이동합니다.',
            list_html=_article_items_html(items),
            crumb_parts=[("홈", "/"), ("섹션별 뉴스", "/section/"), (s["name"], None)],
            jsonld_list=[
                seo_kit.collection_jsonld(title, desc, url, [(a.get("title"), seo_kit.article_url(a.get("id"))) for a in items]),
                seo_kit.hub_breadcrumb_jsonld(s["name"], url, "섹션별 뉴스", index_url),
            ],
            base_dir=base, here_key=f'section:{s["slug"]}',
        ))
    stats["sections"] = len(sections)

    # ---- 지역 ----
    reg_cfg = seo_kit.load_regions(base)
    min_r = int(reg_cfg.get("min_articles") or 2)
    region_pages = []
    for r in reg_cfg.get("regions") or []:
        items = [a for a in articles_sorted if _matches(_match_text(a), r.get("keywords") or [])]
        if len(items) >= min_r:
            region_pages.append((r, items))
    idx_url = f"{seo_kit.SITE_URL}/region/"
    idx_title = "지역별 뉴스 — 경인기독교신문 smallact"
    idx_desc = "인천·경기·서울 지역 관련 기사를 지역별로 모았습니다."
    _write(base / "region" / "index.html", _render_hub_page(
        hub_tpl, canonical_url=idx_url, page_title=idx_title, meta_description=idx_desc,
        h1="지역별 뉴스", intro="지역 낱말이 제목·리드·배지에 들어간 기사를 모은 지역별 목록입니다.",
        list_html='<ul class="item-list">' + "".join(
            f'<li><h2><a href="/region/{seo_kit.esc(r["slug"])}.html">{seo_kit.esc(r["name"])} 지역 뉴스</a></h2>'
            f'<p class="item-meta">기사 {len(items)}건</p></li>'
            for r, items in region_pages
        ) + "</ul>",
        crumb_parts=[("홈", "/"), ("지역별 뉴스", None)],
        jsonld_list=[
            seo_kit.collection_jsonld(idx_title, idx_desc, idx_url, [(f'{r["name"]} 지역 뉴스', f'{seo_kit.SITE_URL}/region/{r["slug"]}.html') for r, _ in region_pages]),
            seo_kit.hub_breadcrumb_jsonld("지역별 뉴스", idx_url),
        ],
        base_dir=base, here_key="region-index",
    ))
    for r, items in region_pages:
        url = f'{seo_kit.SITE_URL}/region/{r["slug"]}.html'
        title = f'{r["name"]} 지역 뉴스 — 경인기독교신문 smallact'
        desc = f'{r["name"]} 지역 관련 기사 {len(items)}건을 모았습니다.'
        _write(base / "region" / f'{r["slug"]}.html', _render_hub_page(
            hub_tpl, canonical_url=url, page_title=title, meta_description=desc,
            h1=f'{r["name"]} 지역 뉴스',
            intro=f'{r["name"]} 지역 낱말이 들어간 기사 {len(items)}건입니다.',
            list_html=_article_items_html(items),
            crumb_parts=[("홈", "/"), ("지역별 뉴스", "/region/"), (f'{r["name"]} 지역', None)],
            jsonld_list=[
                seo_kit.collection_jsonld(title, desc, url, [(a.get("title"), seo_kit.article_url(a.get("id"))) for a in items]),
                seo_kit.hub_breadcrumb_jsonld(f'{r["name"]} 지역', url, "지역별 뉴스", idx_url),
            ],
            base_dir=base, here_key=f'region:{r["slug"]}',
        ))
    stats["regions"] = len(region_pages)

    # ---- 주제 ----
    top_cfg = seo_kit.load_topics(base)
    min_t = int(top_cfg.get("min_articles") or 3)
    topic_pages = []
    for t in top_cfg.get("topics") or []:
        items = [a for a in articles_sorted if _matches(_match_text(a), t.get("keywords") or [])]
        if len(items) >= min_t:
            topic_pages.append((t, items))
    idx_url = f"{seo_kit.SITE_URL}/topic/"
    idx_title = "주제별 뉴스 — 경인기독교신문 smallact"
    idx_desc = "가톨릭·교회·경제·정치·법조·복지 등 주제별 기사 목록."
    _write(base / "topic" / "index.html", _render_hub_page(
        hub_tpl, canonical_url=idx_url, page_title=idx_title, meta_description=idx_desc,
        h1="주제별 뉴스", intro="주제 낱말이 제목·리드·배지에 들어간 기사를 모은 주제별 목록입니다.",
        list_html='<ul class="item-list">' + "".join(
            f'<li><h2><a href="/topic/{seo_kit.esc(t["slug"])}.html">{seo_kit.esc(t["name"])}</a></h2>'
            f'<p class="item-meta">기사 {len(items)}건</p></li>'
            for t, items in topic_pages
        ) + "</ul>",
        crumb_parts=[("홈", "/"), ("주제별 뉴스", None)],
        jsonld_list=[
            seo_kit.collection_jsonld(idx_title, idx_desc, idx_url, [(t["name"], f'{seo_kit.SITE_URL}/topic/{t["slug"]}.html') for t, _ in topic_pages]),
            seo_kit.hub_breadcrumb_jsonld("주제별 뉴스", idx_url),
        ],
        base_dir=base, here_key="topic-index",
    ))
    for t, items in topic_pages:
        url = f'{seo_kit.SITE_URL}/topic/{t["slug"]}.html'
        title = f'{t["name"]} — 경인기독교신문 smallact'
        desc = f'{t.get("desc") or t["name"]} {len(items)}건을 모았습니다.'
        _write(base / "topic" / f'{t["slug"]}.html', _render_hub_page(
            hub_tpl, canonical_url=url, page_title=title, meta_description=desc,
            h1=t["name"], intro=f'{t.get("desc") or t["name"]} — {len(items)}건입니다.',
            list_html=_article_items_html(items),
            crumb_parts=[("홈", "/"), ("주제별 뉴스", "/topic/"), (t["name"], None)],
            jsonld_list=[
                seo_kit.collection_jsonld(title, desc, url, [(a.get("title"), seo_kit.article_url(a.get("id"))) for a in items]),
                seo_kit.hub_breadcrumb_jsonld(t["name"], url, "주제별 뉴스", idx_url),
            ],
            base_dir=base, here_key=f'topic:{t["slug"]}',
        ))
    stats["topics"] = len(topic_pages)

    # ---- 기자(byline) ----
    by_author = {}
    for a in articles_sorted:
        by = (a.get("author") or "경인기독교신문 편집국").strip()
        by_author.setdefault(by, []).append(a)
    idx_url = f"{seo_kit.SITE_URL}/author/"
    idx_title = "기자별 기사 — 경인기독교신문 smallact"
    idx_desc = "경인기독교신문 smallact 기사에 표시된 기자(필명·부서)별 기사 목록."
    author_rows = sorted(by_author.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    _write(base / "author" / "index.html", _render_hub_page(
        hub_tpl, canonical_url=idx_url, page_title=idx_title, meta_description=idx_desc,
        h1="기자별 기사", intro="기사에 표시된 기자(필명·부서) 표기별 기사 목록입니다. 기사 데이터의 표기를 그대로 썼습니다.",
        list_html='<ul class="item-list">' + "".join(
            f'<li><h2><a href="/author/{seo_kit.author_slug(by)}.html">{seo_kit.esc(by)}</a></h2>'
            f'<p class="item-meta">기사 {len(items)}건</p></li>'
            for by, items in author_rows
        ) + "</ul>",
        crumb_parts=[("홈", "/"), ("기자별 기사", None)],
        jsonld_list=[
            seo_kit.collection_jsonld(idx_title, idx_desc, idx_url, [(by, seo_kit.author_url(by)) for by, _ in author_rows]),
            seo_kit.hub_breadcrumb_jsonld("기자별 기사", idx_url),
        ],
        base_dir=base, here_key="author-index",
    ))
    for by, items in author_rows:
        url = seo_kit.author_url(by)
        title = f"{by} 기사 — 경인기독교신문 smallact"
        desc = f"경인기독교신문 smallact '{by}' 표기 기사 {len(items)}건."
        _write(base / "author" / f"{seo_kit.author_slug(by)}.html", _render_hub_page(
            hub_tpl, canonical_url=url, page_title=title, meta_description=desc,
            h1=by, intro=f'기사에 "{by}"(으)로 표시된 기사 {len(items)}건입니다.',
            list_html=_article_items_html(items),
            crumb_parts=[("홈", "/"), ("기자별 기사", "/author/"), (by, None)],
            jsonld_list=[
                seo_kit.collection_jsonld(title, desc, url, [(a.get("title"), seo_kit.article_url(a.get("id"))) for a in items]),
                seo_kit.hub_breadcrumb_jsonld(by, url, "기자별 기사", idx_url),
            ],
            base_dir=base, here_key=f"author:{seo_kit.author_slug(by)}",
        ))
    stats["authors"] = len(author_rows)

    # ---- 전체 기사 목록 ----
    arch_url = f"{seo_kit.SITE_URL}/archive.html"
    arch_title = "전체 기사 목록 — 경인기독교신문 smallact"
    arch_desc = f"경인기독교신문 smallact 전체 기사 {len(articles_sorted)}건을 날짜별로 모았습니다."
    _write(base / "archive.html", _render_hub_page(
        hub_tpl, canonical_url=arch_url, page_title=arch_title, meta_description=arch_desc,
        h1="전체 기사 목록", intro=f"전체 기사 {len(articles_sorted)}건을 발행 날짜별로 모았습니다.",
        list_html=_archive_list_html(articles_sorted),
        crumb_parts=[("홈", "/"), ("전체 기사 목록", None)],
        jsonld_list=[
            seo_kit.collection_jsonld(arch_title, arch_desc, arch_url, [(a.get("title"), seo_kit.article_url(a.get("id"))) for a in articles_sorted]),
            seo_kit.hub_breadcrumb_jsonld("전체 기사 목록", arch_url),
        ],
        base_dir=base, here_key="archive",
    ))

    # ---- 소개·연락처 (템플릿 복사) ----
    for name in ("about.html", "contact.html"):
        src = templates / name
        if src.exists():
            _write(base / name, _read(src))

    stats["articles"] = len(articles_sorted)
    stats["archive"] = 1
    if now is not None:
        stats["built_at"] = now.isoformat(timespec="seconds")
    return stats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="smallact.kr 허브 페이지 생성기")
    parser.add_argument("--base", default=str(HERE), help="사이트 루트 폴더 (data/articles.json 이 있는 곳)")
    args = parser.parse_args(argv)
    stats = build_hubs(args.base)
    print("[허브 페이지 생성 완료] " + ", ".join(f"{k}={v}" for k, v in stats.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
