# -*- coding: utf-8 -*-
import re
"""
경인기독교신문(smallact.kr) 기사별 정적 HTML 페이지 생성기
- data/articles.json 의 원문을 한 글자도 바꾸지 않고 article/<ID>.html 로 생성
- 사용법:
    python build_articles.py            # 전체 기사 생성
    python build_articles.py --limit 3  # 최근 3건만 선행 생성
    python build_articles.py --exclude kicn-20261217-009  # 특정 기사 제외
- 광고 지면 틀(양옆 기둥·하단 슬롯)의 소재는 data/ads.json 한 곳에서 바꾼다.
"""
import argparse
import html
import json
import pathlib
from PIL import Image

import seo_kit

WEB_DIR = pathlib.Path(__file__).resolve().parent
ARTICLES_FILE = WEB_DIR / "data" / "articles.json"
ADS_FILE = WEB_DIR / "data" / "ads.json"
TEMPLATE_FILE = WEB_DIR / "templates" / "article.html"
INDEX_FILE = WEB_DIR / "index.html"
OUT_DIR = WEB_DIR / "article"
SITE_URL = "https://smallact.kr"
DEFAULT_OG_IMAGE = f"{SITE_URL}/assets/ci/og_smallact_cover.jpg"

HERO_COMMENTS = {
    "kicn-20261216-008": "<!-- 국세청 보도이미지 오면 교체 예정 -->",
    "kicn-20261215-006": "<!-- 보조 사진: 보건환경연구원 검사실 재촬영 사진 오면 교체 -->",
}


def load_ads_config() -> dict:
    """data/ads.json 의 광고 지면 슬롯 설정을 읽는다. 파일이 없으면 빈 설정."""
    if not ADS_FILE.exists():
        return {}
    try:
        return json.loads(ADS_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"WARN: data/ads.json 을 읽지 못했습니다: {exc}")
        return {}


def render_ad_slot(slot, slot_name: str) -> str:
    """광고 슬롯 1개(또는 리스트로 쌓인 복수 슬롯)를 HTML 로 그린다. 없거나 enabled=false 면 빈 문자열."""
    if isinstance(slot, list):
        parts = [render_ad_slot(item, slot_name) for item in slot]
        return "".join(p for p in parts if p)
    if not isinstance(slot, dict) or not slot.get("enabled", True):
        return ""
    esc = html.escape
    kind = slot.get("type") or "placeholder"
    if kind == "image_banner":
        variant = str(slot.get("variant") or "stabar")
        ad_name = str(slot.get("ad") or slot.get("title") or "광고")
        link_url = str(slot.get("url") or "").strip()
        img_url = str(slot.get("image") or "").strip()
        alt_txt = str(slot.get("alt") or f"{ad_name} 광고 배너")
        out = [
            f'<div class="ad-slot ad-slot--{esc(variant, quote=True)} ad-slot--img" data-ad-slot="{esc(slot_name, quote=True)}" '
            f'role="complementary" aria-label="{esc(ad_name, quote=True)} 광고">'
        ]
        out.append(f'<span class="ad-chip">{esc(str(slot.get("label") or "광고"))}</span>')
        if img_url:
            img_tag = f'<img class="ad-img-banner" src="{esc(img_url, quote=True)}" alt="{esc(alt_txt, quote=True)}" loading="lazy" />'
            if link_url:
                out.append(f'<a class="ad-img-link" href="{esc(link_url, quote=True)}" aria-label="{esc(ad_name, quote=True)} 제품·상담 안내 페이지 열기">{img_tag}</a>')
            else:
                out.append(img_tag)
        if slot.get("phone"):
            cta = str(slot.get("cta") or "상담")
            call_inner = (
                f'<span class="ad-call-label">{esc(cta)}</span> '
                f'<span class="ad-call-num">{esc(str(slot["phone"]))}</span>'
            )
            tel = str(slot.get("tel") or "")
            if tel:
                out.append(f'<a class="ad-call" href="{esc(tel, quote=True)}">{call_inner}</a>')
            else:
                out.append(f'<div class="ad-call">{call_inner}</div>')
        if slot.get("note"):
            out.append(f'<p class="ad-note">{esc(str(slot["note"]))}</p>')
        out.append("</div>")
        return "".join(out)
    if kind == "banner":
        variant = str(slot.get("variant") or "ubi")
        ad_name = str(slot.get("ad") or slot.get("title") or "광고")
        link_url = str(slot.get("url") or "").strip()
        out = [
            f'<div class="ad-slot ad-slot--{esc(variant, quote=True)}" data-ad-slot="{esc(slot_name, quote=True)}" '
            f'role="complementary" aria-label="{esc(ad_name, quote=True)} 광고">'
        ]
        out.append(f'<span class="ad-chip">{esc(str(slot.get("label") or "광고"))}</span>')
        if link_url:
            out.append(
                f'<a class="ad-link" href="{esc(link_url, quote=True)}" '
                f'aria-label="{esc(ad_name, quote=True)} 상담 안내 페이지 열기">'
            )
        if slot.get("eyebrow"):
            out.append(f'<div class="ad-eyebrow">{esc(str(slot["eyebrow"]))}</div>')
        if slot.get("badge"):
            out.append(f'<div class="ad-badge">{esc(str(slot["badge"]))}</div>')
        if slot.get("title"):
            out.append(f'<div class="ad-title">{esc(str(slot["title"]))}</div>')
        if slot.get("sub"):
            out.append(f'<p class="ad-sub">{esc(str(slot["sub"]))}</p>')
        if link_url:
            out.append('<span class="ad-more">상담 안내 보기 →</span></a>')
        if slot.get("phone"):
            cta = str(slot.get("cta") or "상담")
            call_inner = (
                f'<span class="ad-call-label">{esc(cta)}</span> '
                f'<span class="ad-call-num">{esc(str(slot["phone"]))}</span>'
            )
            tel = str(slot.get("tel") or "")
            if tel:
                out.append(f'<a class="ad-call" href="{esc(tel, quote=True)}">{call_inner}</a>')
            else:
                out.append(f'<div class="ad-call">{call_inner}</div>')
        if slot.get("contact"):
            out.append(f'<div class="ad-contact">{esc(str(slot["contact"]))}</div>')
        if slot.get("note"):
            out.append(f'<p class="ad-note">{esc(str(slot["note"]))}</p>')
        out.append("</div>")
        return "".join(out)
    # placeholder: 소재 확정 전 더미 표시
    label = str(slot.get("label") or "광고")
    title = str(slot.get("title") or "광고 지면")
    sub = str(slot.get("sub") or "이 자리에 광고가 들어갑니다")
    return (
        f'<div class="ad-slot ad-slot--placeholder" data-ad-slot="{esc(slot_name, quote=True)}" '
        f'role="complementary" aria-label="{esc(title, quote=True)}">'
        f'<span class="ad-chip">{esc(label)}</span>'
        f'<div class="ad-title">{esc(title)}</div>'
        f'<p class="ad-sub">{esc(sub)}</p>'
        f"</div>"
    )


def render_ad_placeholders(ads: dict) -> dict:
    """기사 템플릿의 {{AD_LEFT_HTML}} / {{AD_RIGHT_HTML}} / {{AD_BOTTOM_HTML}} 에 넣을 문자열."""
    slots = ads.get("slots") if isinstance(ads, dict) else {}
    if not isinstance(slots, dict):
        slots = {}
    left = render_ad_slot(slots.get("left"), "left")
    right = render_ad_slot(slots.get("right"), "right")
    bottom = render_ad_slot(slots.get("bottom"), "bottom")
    return {
        "{{AD_LEFT_HTML}}": f'<div class="ad-rail-inner">{left}</div>' if left else "",
        "{{AD_RIGHT_HTML}}": f'<div class="ad-rail-inner">{right}</div>' if right else "",
        "{{AD_BOTTOM_HTML}}": f'<div class="ad-bottom" aria-label="광고">{bottom}</div>' if bottom else "",
    }


INDEX_AD_MARKERS = {
    "left": ("<!-- AD_RAIL_LEFT_START -->", "<!-- AD_RAIL_LEFT_END -->"),
    "right": ("<!-- AD_RAIL_RIGHT_START -->", "<!-- AD_RAIL_RIGHT_END -->"),
}


def update_index_ads(ads: dict) -> bool:
    """index.html 의 광고 기둥 마커 사이만 ads.json 내용으로 바꾼다.
    마커 바깥(기사 데이터 FALLBACK_ARTICLES 포함)은 건드리지 않고, 줄바꿈도 그대로 둔다."""
    if not INDEX_FILE.exists():
        return False
    text = INDEX_FILE.read_bytes().decode("utf-8")
    slots = ads.get("slots") if isinstance(ads, dict) else {}
    if not isinstance(slots, dict):
        slots = {}
    changed = False
    for name, (start, end) in INDEX_AD_MARKERS.items():
        if start not in text or end not in text:
            continue
        s = text.index(start) + len(start)
        e = text.index(end)
        if e < s:
            continue
        slot_html = render_ad_slot(slots.get(name), name)
        inner = f'<div class="ad-rail-inner">{slot_html}</div>' if slot_html else ""
        new_text = text[:s] + inner + text[e:]
        if new_text != text:
            text = new_text
            changed = True
    if changed:
        INDEX_FILE.write_bytes(text.encode("utf-8"))
    return changed


def get_image_dimensions(rel_path: str):
    if not rel_path:
        return None, None
    img_path = WEB_DIR / rel_path.lstrip("/")
    if not img_path.exists():
        return None, None
    try:
        with Image.open(img_path) as im:
            return im.size
    except Exception:
        return None, None


def render_body_html(body_val) -> tuple[str, int, int, list[tuple[str, str]]]:
    """body 배열을 원문 한 글자도 바꾸지 않고 <p> / <h2>(앵커 포함)로 변환하고 (html, p_count, h2_count, section_headings) 반환."""
    if isinstance(body_val, str):
        paras = [p for p in body_val.split("\n\n") if p.strip()]
    elif isinstance(body_val, list):
        paras = [p for p in body_val if isinstance(p, str) and p.strip()]
    else:
        paras = []

    blocks = []
    p_count = 0
    h2_count = 0
    section_headings: list[tuple[str, str]] = []

    def add_heading(raw_h: str):
        nonlocal h2_count
        h2_count += 1
        anchor_id = f"sec-{h2_count}"
        clean_title = raw_h.lstrip("■").strip()
        section_headings.append((anchor_id, clean_title or raw_h.strip()))
        blocks.append(
            f'<h2 id="{anchor_id}" class="sec-heading">'
            f'<span class="sec-num">{h2_count:02d}</span> {html.escape(clean_title or raw_h)}'
            f"</h2>"
        )

    for para in paras:
        if "\n" in para:
            for line in para.split("\n"):
                if not line.strip():
                    continue
                if line.startswith("■"):
                    add_heading(line)
                else:
                    blocks.append(f"<p>{html.escape(line)}</p>")
                    p_count += 1
        else:
            if para.startswith("■"):
                add_heading(para)
            else:
                blocks.append(f"<p>{html.escape(para)}</p>")
                p_count += 1
    return "\n        ".join(blocks), p_count, h2_count, section_headings


def build_bottom_toc_html(articles: list[dict], current_id: str) -> str:
    """전체 기사 목록(1..N)을 하단 번호별 클릭 목차로 생성한다."""
    items = []
    for idx, item in enumerate(articles, 1):
        oid = item.get("id") or ""
        if not oid:
            continue
        otitle = item.get("title") or oid
        osec = item.get("section") or "뉴스"
        odate = item.get("date") or ""
        cur_cls = " toc-current" if oid == current_id else ""
        items.append(
            f'<li class="toc-item{cur_cls}">'
            f'<span class="toc-num">{idx}</span>'
            f'<div class="toc-body">'
            f'<span class="toc-meta">{html.escape(osec)} · {html.escape(odate)}</span>'
            f'<a href="{html.escape(oid)}.html">{html.escape(otitle)}</a>'
            f"</div></li>"
        )
    return (
        f'<section class="bottom-toc-box" id="bottom-toc" aria-label="전체 기사 번호별 목차">\n'
        f'  <div class="bottom-toc-head">'
        f'<h2>📑 경인기독교신문 번호별 전체 목차 (1 ~ {len(items)}번 · 클릭하면 바로 이동)</h2>'
        f'<a href="/" style="font-size:0.84rem;font-weight:700;text-decoration:none;">전체 지면 홈 →</a>'
        f"</div>\n"
        f'  <ol class="toc-grid">\n    ' + "\n    ".join(items) + "\n  </ol>\n"
        f"</section>"
    )


def build_articles(limit: int | None = None, exclude: set[str] | None = None) -> list[dict]:
    articles = json.loads(ARTICLES_FILE.read_text(encoding="utf-8"))
    template = TEMPLATE_FILE.read_text(encoding="utf-8")
    ads = load_ads_config()
    ad_replacements = render_ad_placeholders(ads)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    exclude = exclude or set()
    filtered = [a for a in articles if a.get("id") not in exclude]
    targets = filtered[:limit] if (limit is not None and limit > 0) else filtered
    reports = []

    for a in targets:
        aid = a["id"]
        title = a.get("title") or "확인 불가"
        subtitle = a.get("subtitle") or ""
        section = a.get("section") or "확인 불가"
        badge = a.get("badge") or section
        author = a.get("author") or "확인 불가"
        date_str = a.get("date") or "확인 불가"
        read_time = a.get("readTime") or "확인 불가"
        lead = a.get("lead") or ""
        desc_raw = seo_kit.clean_description(a) if lead else "확인 불가"
        canonical_url = f"{SITE_URL}/article/{aid}.html"

        img_rel = a.get("image") or ""
        img_cap = a.get("imageCaption") or a.get("image_caption") or ""
        if img_rel:
            og_image = f"{SITE_URL}/{img_rel.lstrip('/')}"
            w, h = get_image_dimensions(img_rel)
            dim_attrs = f' width="{w}" height="{h}"' if (w and h) else ""
            dim_label = f"{w}x{h}" if (w and h) else "확인 불가"
            cap_html = f"<figcaption>{html.escape(img_cap)}</figcaption>" if img_cap else ""
            hero_comment = HERO_COMMENTS.get(aid, "")
            comment_prefix = f"{hero_comment}\n      " if hero_comment else ""
            image_html = (
                f'{comment_prefix}<figure class="hero-figure">'
                f'<img src="../{html.escape(img_rel.lstrip("/"))}" alt="{html.escape(title)}"{dim_attrs} loading="lazy" />'
                f"{cap_html}</figure>"
            )
        else:
            og_image = DEFAULT_OG_IMAGE
            dim_label = "확인 불가"
            image_html = ""

        # 선택 필드 gallery: [{src, caption}]. 있는 기사에만 대표 사진(hero) 아래로 덧붙인다.
        gallery = a.get("gallery") or []
        if isinstance(gallery, list) and gallery:
            gal_parts = []
            for g in gallery:
                if not isinstance(g, dict):
                    continue
                gsrc = str(g.get("src") or "").strip().lstrip("/")
                if not gsrc:
                    continue
                gcap = str(g.get("caption") or "")
                gw, gh = get_image_dimensions(gsrc)
                gdim_attrs = f' width="{gw}" height="{gh}"' if (gw and gh) else ""
                gcap_html = f"<figcaption>{html.escape(gcap)}</figcaption>" if gcap else ""
                gal_parts.append(
                    '<figure class="hero-figure" style="max-width:640px;margin:0 auto 18px;">'
                    f'<img src="../{html.escape(gsrc)}" alt="{html.escape(gcap or title)}"{gdim_attrs} loading="lazy" />'
                    f"{gcap_html}</figure>"
                )
            if gal_parts:
                image_html += "\n      " + "\n      ".join(gal_parts)

        audio_rel = a.get("audio") or ""
        if audio_rel and (WEB_DIR / audio_rel.lstrip("/")).exists():
            audio_html = (
                f'<div class="audio-box">'
                f'<div class="audio-label">🎙️ 스튜디오 아나운서 기사 음성 듣기</div>'
                f'<audio controls playsinline preload="none" src="../{html.escape(audio_rel.lstrip("/"))}?v=2"></audio>'
                f"</div>"
            )
        else:
            audio_html = ""

        video_rel = str(a.get("video") or "").strip()
        video_html = ""
        if video_rel:
            m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|shorts/|embed/))([A-Za-z0-9_-]{11})", video_rel)
            if m:
                vid = m.group(1)
                video_html = (
                    '<div class="video-box">'
                    '<div class="video-label">🎬 영상으로 보기</div>'
                    '<div class="video-frame">'
                    f'<iframe src="https://www.youtube-nocookie.com/embed/{vid}" '
                    'title="영상으로 보기" loading="lazy" frameborder="0" '
                    'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
                    'allowfullscreen></iframe>'
                    '</div>'
                    f'<div class="video-link"><a href="{html.escape(video_rel)}" target="_blank" rel="noopener">'
                    '유튜브에서 보기 →</a></div>'
                    '</div>'
                )

        subtitle_html = f'<p class="subtitle">{html.escape(subtitle)}</p>' if subtitle else ""
        lead_html = (
            f'<section class="lead-box" aria-label="리드">'
            f'<div class="struct-label">① 리드 · 핵심 도입</div>'
            f'<div>{html.escape(lead)}</div></section>'
        ) if lead else ""

        yama_txt = (a.get("yama") or "").strip()
        slow_hook = (a.get("slowHook") or "").strip()
        hook_part = (
            f'<div class="yama-hook"><strong>한 줄 시선:</strong> {html.escape(slow_hook)}</div>'
            if slow_hook and slow_hook != yama_txt else ""
        )
        if yama_txt or hook_part:
            yama_body = f'<div>{html.escape(yama_txt)}</div>' if yama_txt else ""
            yama_html = (
                f'<section class="yama-box" aria-label="핵심 주제">'
                f'<div class="struct-label yama-lbl">② 핵심 주제</div>'
                f'{yama_body}{hook_part}</section>'
            )
        else:
            yama_html = ""

        summary = a.get("summary") or []
        if summary:
            items = "".join(f"<li>{html.escape(str(s))}</li>" for s in summary)
            summary_html = f'<div class="summary-box"><strong>핵심 요약</strong><ul>{items}</ul></div>'
        else:
            summary_html = ""

        body_html, p_count, h2_count, section_headings = render_body_html(a.get("body"))

        if len(section_headings) >= 2:
            sec_links = "".join(
                f'<li><a href="#{html.escape(sid)}">{idx}. {html.escape(stitle)}</a></li>'
                for idx, (sid, stitle) in enumerate(section_headings, 1)
            )
            section_toc_html = (
                f'<nav class="section-toc-box" aria-label="이 기사의 절별 목차">'
                f'<div class="section-toc-title">📑 이 기사의 절별 목차 (클릭하여 바로 이동)</div>'
                f'<ul class="section-toc-list">{sec_links}</ul></nav>'
            )
        else:
            section_toc_html = ""

        extra_visuals = a.get("extraVisuals") or []
        if isinstance(extra_visuals, list) and extra_visuals:
            ev_blocks = []
            for v in extra_visuals:
                if not isinstance(v, dict) or not v.get("src"):
                    continue
                v_src = str(v["src"]).lstrip("/")
                v_cap = str(v.get("caption") or "")
                vw, vh = get_image_dimensions(v_src)
                v_dim = f' width="{vw}" height="{vh}"' if (vw and vh) else ""
                ev_cap_html = f"<figcaption>{html.escape(v_cap)}</figcaption>" if v_cap else ""
                ev_blocks.append(
                    f'<figure class="hero-figure"><img src="../{html.escape(v_src)}" alt="{html.escape(v_cap or title)}"{v_dim} loading="lazy" />{ev_cap_html}</figure>'
                )
            extra_visuals_html = f'<div class="extra-visuals">{"".join(ev_blocks)}</div>' if ev_blocks else ""
        else:
            extra_visuals_html = ""

        bottom_toc_html = build_bottom_toc_html(articles, aid)

        glossary = a.get("glossary") or []
        if glossary:
            g_items = "".join(
                f'<li><strong>{html.escape(str(g.get("term", "")))}</strong>: {html.escape(str(g.get("desc", "")))}</li>'
                for g in glossary
            )
            glossary_html = f'<div class="glossary-box"><h3>📘 쉬운 용어 사전</h3><ul>{g_items}</ul></div>'
        else:
            glossary_html = ""

        source_txt = a.get("source") or "확인 불가"
        ethics_txt = a.get("ethicsNote") or "언론윤리헌장 9대 원칙 및 언론중재법 준수"

        ld_obj = seo_kit.newsarticle_jsonld(a)
        bc_obj = seo_kit.breadcrumb_jsonld(a)
        ld_json = json.dumps(ld_obj, ensure_ascii=False).replace("</", "<\\/")
        bc_json = json.dumps(bc_obj, ensure_ascii=False).replace("</", "<\\/")
        related_html = seo_kit.render_related_html(
            a, articles, n=5, base_dir=WEB_DIR,
            template_text=(WEB_DIR / "templates" / "related_articles.html").read_text(encoding="utf-8")
            if (WEB_DIR / "templates" / "related_articles.html").exists() else None,
        )

        rendered = template
        replacements = {
            "{{TITLE}}": html.escape(title),
            "{{DESCRIPTION}}": html.escape(desc_raw),
            "{{CANONICAL_URL}}": html.escape(canonical_url),
            "{{OG_IMAGE}}": html.escape(og_image),
            "{{JSON_LD}}": ld_json,
            "{{JSON_LD_BREADCRUMB}}": bc_json,
            "{{RELATED_HTML}}": related_html,
            "{{BREADCRUMB_HTML}}": seo_kit.render_crumb_html(a, WEB_DIR),
            "{{SECTION_URL}}": seo_kit.section_url(a.get("section") or "", WEB_DIR),
            "{{AUTHOR_URL}}": seo_kit.author_url(author),
            "{{DATE_ISO}}": seo_kit.iso_datetime(seo_kit.pub_datetime(a)),
            "{{BADGE}}": html.escape(badge),
            "{{SUBTITLE_HTML}}": subtitle_html,
            "{{DATE}}": html.escape(date_str),
            "{{SECTION}}": html.escape(section),
            "{{AUTHOR}}": html.escape(author),
            "{{READ_TIME}}": html.escape(read_time),
            "{{AUDIO_HTML}}": audio_html,
            "{{LEAD_HTML}}": lead_html,
            "{{YAMA_HTML}}": yama_html,
            "{{SUMMARY_HTML}}": summary_html,
            "{{IMAGE_HTML}}": image_html,
            "{{VIDEO_HTML}}": video_html,
            "{{SECTION_TOC_HTML}}": section_toc_html,
            "{{BODY_HTML}}": body_html,
            "{{EXTRA_VISUALS_HTML}}": extra_visuals_html,
            "{{GLOSSARY_HTML}}": glossary_html,
            "{{BOTTOM_TOC_HTML}}": bottom_toc_html,
            "{{SOURCE}}": html.escape(source_txt),
            "{{ETHICS_NOTE}}": html.escape(ethics_txt),
        }
        replacements.update(ad_replacements)
        for k, v in replacements.items():
            rendered = rendered.replace(k, v)

        out_path = OUT_DIR / f"{aid}.html"
        # 기존 기사 파일과 같은 CRLF 줄바꿈으로 저장한다.
        out_path.write_bytes(rendered.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))

        reports.append({
            "id": aid,
            "title": title,
            "desc_len": len(desc_raw),
            "canonical": canonical_url,
            "p_count": p_count,
            "h2_count": h2_count,
            "img_dim": dim_label,
            "has_jsonld": True,
        })

    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--exclude", action="append", default=[], help="생성에서 뺄 기사 ID (여러 번 지정 가능)")
    args = parser.parse_args()
    res = build_articles(limit=args.limit, exclude=set(args.exclude))
    index_updated = update_index_ads(load_ads_config())
    print(f"BUILT_ARTICLES: count={len(res)} | INDEX_ADS_UPDATED: {index_updated}")
    for r in res:
        print(f"  - {r['id']} | desc={r['desc_len']}ch | p={r['p_count']} h2={r['h2_count']} | img={r['img_dim']} | {r['canonical']}")
