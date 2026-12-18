# -*- coding: utf-8 -*-
"""
smallact.kr(경인기독교신문) 검색 노출(SEO) 공용 도구.

- 표준 라이브러리만 사용합니다(pip 설치 필요 없음).
- 기사 데이터(data/articles.json)를 읽어
  메타 설명, JSON-LD(NewsArticle · BreadcrumbList · Organization · WebSite · CollectionPage),
  섹션/지역/주제/기자 주소, 관련기사 고르기를 만듭니다.
- 기사 본문·제목 글자는 바꾸지 않습니다. (설명문도 리드에서 잘라 쓰기만 합니다.)
"""
from __future__ import annotations

import datetime
import hashlib
import html
import json
import pathlib
import re

SITE_URL = "https://smallact.kr"
SITE_NAME = "경인기독교신문 smallact"
SITE_NAME_ALT = ["경인기독교신문", "smallact"]
ORG_NAME = SITE_NAME
ORG_LOGO_URL = f"{SITE_URL}/assets/ci/publisher_logo_600x60.png"
ORG_LOGO_WIDTH = 600
ORG_LOGO_HEIGHT = 60
DEFAULT_OG_IMAGE = f"{SITE_URL}/assets/ci/og_smallact_cover.jpg"
TELEPHONE = "+82-32-212-2048"
TELEPHONE_DISPLAY = "032-212-2048"
EMAIL = "kwon5jun61@gmail.com"
KST = datetime.timezone(datetime.timedelta(hours=9))

BASE_DIR = pathlib.Path(__file__).resolve().parent

# 배지(badge)에서 키워드로 쓰지 않을 표시용 토막
_BADGE_STOP = {
    "1면 톱", "1면 톱 후보", "1면 주요", "1면 심층 특집", "커버스토리", "주요 종합",
    "결재 대기", "반론 보완 조건부", "오후판", "조간", "제미나이 편집국 공동",
    "제미나이 5선 공동취재", "제미나이 5선 공동", "AI 쉬운 해설", "제미나이",
}


def _load_json(path: pathlib.Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_articles(base_dir=None) -> list:
    base = pathlib.Path(base_dir or BASE_DIR)
    return _load_json(base / "data" / "articles.json", [])


def load_sections(base_dir=None) -> list:
    base = pathlib.Path(base_dir or BASE_DIR)
    data = _load_json(base / "data" / "sections.json", {})
    if isinstance(data, dict):
        return data.get("sections", [])
    return data if isinstance(data, list) else []


def load_regions(base_dir=None) -> dict:
    base = pathlib.Path(base_dir or BASE_DIR)
    data = _load_json(base / "data" / "regions.json", {"min_articles": 2, "regions": []})
    return data if isinstance(data, dict) else {"min_articles": 2, "regions": data}


def load_topics(base_dir=None) -> dict:
    base = pathlib.Path(base_dir or BASE_DIR)
    data = _load_json(base / "data" / "topics.json", {"min_articles": 3, "topics": []})
    return data if isinstance(data, dict) else {"min_articles": 3, "topics": data}


# --------------------------------------------------------------------------
# 주소·날짜
# --------------------------------------------------------------------------

def article_url(article_id: str) -> str:
    return f"{SITE_URL}/article/{article_id}.html"


def section_slug(section: str, base_dir=None) -> str:
    for s in load_sections(base_dir):
        if s.get("name") == section:
            return s.get("slug") or _hash_slug("sec", section)
    return _hash_slug("sec", section)


def section_url(section: str, base_dir=None) -> str:
    return f"{SITE_URL}/section/{section_slug(section, base_dir)}.html"


def section_name_by_slug(slug: str, base_dir=None) -> str:
    for s in load_sections(base_dir):
        if s.get("slug") == slug:
            return s.get("name") or slug
    return slug


def _hash_slug(prefix: str, text: str) -> str:
    return f"{prefix}-{hashlib.sha1((text or '').strip().encode('utf-8')).hexdigest()[:8]}"


def author_slug(byline: str) -> str:
    return _hash_slug("author", byline or "편집국")


def author_url(byline: str) -> str:
    return f"{SITE_URL}/author/{author_slug(byline)}.html"


def pub_datetime(article: dict) -> datetime.datetime:
    """기사 발행 시각(한국시간).

    approved_at(예: '2026-12-17 10:19')이 그 기사 날짜와 같으면 그 시각을 쓰고,
    없으면 기존 관행대로 그 날짜 06:00(KST)으로 둡니다.
    """
    date_s = (article.get("date") or "").strip()
    for key in ("approved_at", "publisherCheckedAt"):
        value = (article.get(key) or "").strip()
        m = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})", value)
        if m and m.group(1) == date_s:
            try:
                return datetime.datetime.strptime(
                    f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M"
                ).replace(tzinfo=KST)
            except ValueError:
                pass
    try:
        return datetime.datetime.strptime(date_s, "%Y-%m-%d").replace(
            hour=6, minute=0, second=0, tzinfo=KST
        )
    except ValueError:
        return datetime.datetime.now(KST).replace(microsecond=0)


def iso_datetime(dt: datetime.datetime) -> str:
    return dt.isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# 설명문·키워드
# --------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"[.?!](?:[”\"’'])?(?=\s|$)")


def clean_description(article: dict, limit: int = 155) -> str:
    """리드(lead)를 문장이 끊기지 않게 잘라 meta description으로 쓴다.

    - 155자 이내면 그대로.
    - 넘으면 155자 안의 마지막 문장 끝(., ?, !)에서 자른다.
    - 한 문장이 너무 길면 낱말 사이에서 자르고 말줄임표(…)를 붙인다.
    """
    lead = (article.get("lead") or article.get("subtitle") or article.get("title") or "").strip()
    lead = re.sub(r"\s+", " ", lead)
    if not lead:
        return (article.get("title") or "").strip()
    if len(lead) <= limit:
        return lead

    head = lead[:limit]
    matches = list(_SENTENCE_END.finditer(head))
    if matches and matches[-1].end() >= 40:
        return head[: matches[-1].end()].strip()

    space = head.rfind(" ")
    if space >= 40:
        return head[:space].rstrip(" ,·/") + "…"
    return head.rstrip() + "…"


def keywords_for(article: dict, max_items: int = 8) -> list:
    """배지(badge)에 이미 적힌 주제 낱말 + 섹션 이름을 키워드로 쓴다(새로 지어내지 않음)."""
    out = []
    badge = article.get("badge") or ""
    for token in re.split(r"\s*·\s*", badge):
        token = token.strip()
        if not token or token in _BADGE_STOP:
            continue
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", token):
            continue
        if re.search(r"(결재|반론|공동취재|조간|오후판)", token):
            continue
        if token not in out:
            out.append(token)
    section = (article.get("section") or "").strip()
    if section and section not in out:
        out.append(section)
    return out[:max_items]


# --------------------------------------------------------------------------
# 구조화 데이터 (JSON-LD)
# --------------------------------------------------------------------------

def _image_object(article: dict):
    rel = (article.get("image") or "").strip()
    if rel:
        url = f"{SITE_URL}/{rel.lstrip('/')}"
        obj = {"@type": "ImageObject", "url": url}
        w = article.get("imageWidth")
        h = article.get("imageHeight")
        if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
            obj["width"] = w
            obj["height"] = h
        return obj
    return {"@type": "ImageObject", "url": DEFAULT_OG_IMAGE, "width": 1200, "height": 630}


def publisher_node() -> dict:
    return {
        "@type": "Organization",
        "@id": f"{SITE_URL}/#organization",
        "name": ORG_NAME,
        "url": f"{SITE_URL}/",
        "logo": {
            "@type": "ImageObject",
            "url": ORG_LOGO_URL,
            "width": ORG_LOGO_WIDTH,
            "height": ORG_LOGO_HEIGHT,
        },
    }


def newsarticle_jsonld(article: dict) -> dict:
    aid = article.get("id", "")
    url = article_url(aid)
    dt = iso_datetime(pub_datetime(article))
    byline = (article.get("author") or "경인기독교신문 편집국").strip()
    kws = keywords_for(article)
    return {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": article.get("title") or "",
        "description": clean_description(article),
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": dt,
        "dateModified": dt,
        "author": {
            "@type": "Person",
            "name": byline,
            "url": author_url(byline),
        },
        "publisher": publisher_node(),
        "image": [_image_object(article)],
        "articleSection": article.get("section") or "",
        "keywords": ", ".join(kws),
        "inLanguage": "ko",
        "isAccessibleForFree": True,
    }


def breadcrumb_jsonld(article: dict, base_dir=None) -> dict:
    section = article.get("section") or "뉴스"
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE_URL}/"},
            {
                "@type": "ListItem",
                "position": 2,
                "name": section,
                "item": section_url(section, base_dir),
            },
            {
                "@type": "ListItem",
                "position": 3,
                "name": article.get("title") or "",
                "item": article_url(article.get("id", "")),
            },
        ],
    }


def organization_jsonld(base_dir=None) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": f"{SITE_URL}/#organization",
        "name": ORG_NAME,
        "alternateName": SITE_NAME_ALT,
        "url": f"{SITE_URL}/",
        "logo": {
            "@type": "ImageObject",
            "url": ORG_LOGO_URL,
            "width": ORG_LOGO_WIDTH,
            "height": ORG_LOGO_HEIGHT,
        },
        "contactPoint": [
            {
                "@type": "ContactPoint",
                "telephone": TELEPHONE,
                "email": EMAIL,
                "contactType": "고충처리·제보·정정",
                "areaServed": "KR",
                "availableLanguage": "ko",
            }
        ],
    }


def website_jsonld() -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "@id": f"{SITE_URL}/#website",
        "name": ORG_NAME,
        "alternateName": SITE_NAME_ALT,
        "url": f"{SITE_URL}/",
        "inLanguage": "ko",
        "publisher": {"@id": f"{SITE_URL}/#organization"},
    }


def collection_jsonld(title: str, description: str, url: str, items: list) -> dict:
    """허브 페이지용 CollectionPage + ItemList. items: [(제목, 절대주소), ...]"""
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": description,
        "url": url,
        "inLanguage": "ko",
        "isPartOf": {"@id": f"{SITE_URL}/#website"},
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(items),
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "url": u}
                for i, (n, u) in enumerate(items[:100])
            ],
        },
    }


def hub_breadcrumb_jsonld(name: str, url: str, parent_name: str = None, parent_url: str = None) -> dict:
    items = [{"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE_URL}/"}]
    if parent_name and parent_url:
        items.append({"@type": "ListItem", "position": 2, "name": parent_name, "item": parent_url})
    items.append({"@type": "ListItem", "position": len(items) + 1, "name": name, "item": url})
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}


def jsonld_script(obj_or_list) -> str:
    """JSON-LD를 <script> 태그로. 리스트면 @graph 하나로 묶는다."""
    if isinstance(obj_or_list, list):
        data = {"@context": "https://schema.org", "@graph": [dict(x) for x in obj_or_list]}
        for node in data["@graph"]:
            node.pop("@context", None)
    else:
        data = obj_or_list
    text = json.dumps(data, ensure_ascii=False, indent=None, separators=(",", ":"))
    return '<script type="application/ld+json">' + text.replace("</", "<\\/") + "</script>"


# --------------------------------------------------------------------------
# 관련기사
# --------------------------------------------------------------------------

_WORD = re.compile(r"[가-힣A-Za-z0-9]{2,}")
_WORD_STOP = {
    "기자", "부장", "국장", "팀장", "실장", "위원", "우리", "이번", "오늘", "어제", "내년",
    "올해", "지난", "가운데", "대한", "통해", "위해", "관련", "따라", "대해", "모두", "한편",
    "것으로", "밝혔다", "전했다", "말했다", "설명", "가능", "필요", "이상", "이하", "이후",
}


def _words(*texts) -> set:
    out = set()
    for t in texts:
        for w in _WORD.findall(t or ""):
            if w not in _WORD_STOP and len(w) >= 2:
                out.add(w)
    return out


def _region_names(article: dict, base_dir=None) -> set:
    text = " ".join([
        article.get("title") or "", article.get("subtitle") or "",
        article.get("lead") or "", article.get("badge") or "",
    ])
    out = set()
    for r in (load_regions(base_dir).get("regions") or []):
        for kw in r.get("keywords") or []:
            if kw and kw in text:
                out.add(r.get("slug") or r.get("name"))
                break
    return out


def related_articles(article: dict, articles: list, n: int = 5, base_dir=None) -> list:
    """같은 섹션·비슷한 주제·같은 지역·최신 순으로 관련기사 n건을 고른다."""
    aid = article.get("id")
    sec = article.get("section") or ""
    my_kw = set(keywords_for(article))
    my_words = _words(article.get("title"), article.get("badge"), article.get("subtitle"))
    my_regions = _region_names(article, base_dir)
    scored = []
    for other in articles:
        oid = other.get("id")
        if not oid or oid == aid:
            continue
        score = 0.0
        if (other.get("section") or "") == sec:
            score += 4
        score += 2.0 * len(my_kw & set(keywords_for(other)))
        score += 2.0 * len(my_regions & _region_names(other, base_dir))
        ow = _words(other.get("title"), other.get("badge"), other.get("subtitle"))
        overlap = len(my_words & ow)
        score += min(overlap, 4) * 1.0
        scored.append((score, other.get("date") or "", oid, other))
    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    picked = [x[3] for x in scored if x[0] > 0][:n]
    if len(picked) < n:
        have = {p.get("id") for p in picked}
        for _, _, _, other in sorted(scored, key=lambda x: (x[1], x[2]), reverse=True):
            if other.get("id") not in have:
                picked.append(other)
                have.add(other.get("id"))
            if len(picked) >= n:
                break
    return picked[:n]


def render_crumb_html(article: dict, base_dir=None) -> str:
    """기사 페이지 위쪽에 보이는 길잡이(홈 › 섹션별 뉴스 › 섹션 › 기사 제목)."""
    section = article.get("section") or "뉴스"
    slug = section_slug(section, base_dir)
    return (
        '<a href="/">홈</a> › '
        '<a href="/section/">섹션별 뉴스</a> › '
        f'<a href="/section/{esc(slug)}.html">{esc(section)}</a> › '
        f'<span>{esc(article.get("title"))}</span>'
    )


def render_related_html(article: dict, articles: list, template_text: str = None, n: int = 5, base_dir=None) -> str:
    rels = related_articles(article, articles, n=n, base_dir=base_dir)
    if not rels:
        return ""
    items = "".join(
        f'<li><a href="/article/{html.escape(r.get("id", ""), quote=True)}.html">'
        f'<span class="rel-sec">{html.escape(r.get("section") or "")}</span> '
        f'{html.escape(r.get("title") or "")}</a>'
        f'<span class="rel-date">{html.escape(r.get("date") or "")}</span></li>'
        for r in rels
    )
    if template_text:
        return template_text.replace("{{ITEMS}}", items)
    return (
        '<section class="related-box" aria-label="관련기사">'
        "<h2>관련기사</h2>"
        f'<ul class="related-list">{items}</ul>'
        "</section>"
    )


# --------------------------------------------------------------------------
# 기타
# --------------------------------------------------------------------------

def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def render_template(template_text: str, mapping: dict) -> str:
    out = template_text
    for key, value in mapping.items():
        out = out.replace("{{" + key + "}}", str(value))
    return out
