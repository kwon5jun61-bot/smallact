# -*- coding: utf-8 -*-
"""
경인기독교신문(smallact.kr) 기사 AI 아나운서 음성(MP3) 일괄 생성기
- 카카오톡 인앱 브라우저·Netlify 정적 호스팅(smallact.kr)·PC/모바일 브라우저 전 환경 100% 호환
- Microsoft Neural 한국어 음성(ko-KR-SunHiNeural) 사용
"""
import asyncio
import json
import pathlib
import re
import sys
import edge_tts

WEB_DIR = pathlib.Path(r"D:\kicn_ai_newsroom\website_kicn_kr")
ARTICLES_FILE = WEB_DIR / "data" / "articles.json"
AUDIO_DIR = WEB_DIR / "assets" / "audio"
VOICE = "ko-KR-SunHiNeural"
RATE = "-2%"


def clean_for_speech(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\[확인 필요[^\]]*\]", " 확인 필요 사항입니다. ", s)
    s = re.sub(r"[■◆●•▲▶★✦※①②③④⑤⑥⑦⑧⑨]", " ", s)
    s = re.sub(r"[<>「」『』\[\]]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def build_script(article: dict) -> str:
    parts = ["경인기독교신문 스몰액트 기사입니다."]
    title = clean_for_speech(article.get("title", ""))
    subtitle = clean_for_speech(article.get("subtitle", ""))
    lead = clean_for_speech(article.get("lead", ""))
    body = article.get("body") or []
    if isinstance(body, str):
        body = [p.strip() for p in body.split("\n\n") if p.strip()]
    if title:
        parts.append(f"제목. {title}.")
    if subtitle:
        parts.append(f"{subtitle}.")
    if lead:
        parts.append(f"주요 내용입니다. {lead}")
    for para in body:
        cp = clean_for_speech(para)
        if cp:
            parts.append(cp)
    parts.append("이상 경인기독교신문에서 전해드렸습니다.")
    return "\n".join(parts)


async def synth_one(text: str, out_path: pathlib.Path):
    comm = edge_tts.Communicate(text, VOICE, rate=RATE)
    await comm.save(str(out_path))


async def main():
    target_date = sys.argv[1] if len(sys.argv) > 1 else "2026-12-16"
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    articles = json.loads(ARTICLES_FILE.read_text(encoding="utf-8"))
    targets = [a for a in articles if str(a.get("date", "")) == target_date]
    if not targets:
        print(f"No articles found for date={target_date}")
        return

    for a in targets:
        aid = a["id"]
        out_mp3 = AUDIO_DIR / f"{aid}.mp3"
        script = build_script(a)
        await synth_one(script, out_mp3)
        size = out_mp3.stat().st_size
        if size < 4096:
            raise RuntimeError(f"Generated MP3 too small for {aid}: {size} bytes")
        a["audio"] = f"assets/audio/{aid}.mp3"
        print(f"OK {aid}.mp3 ({size:,} bytes) | chars={len(script)}")

    ARTICLES_FILE.write_text(json.dumps(articles, ensure_ascii=False, indent=2), encoding="utf-8")
    total_mb = sum((AUDIO_DIR / f"{a['id']}.mp3").stat().st_size for a in targets) / (1024 * 1024)
    print(f"AUDIO_DONE: count={len(targets)} date={target_date} total_size={total_mb:.2f}MB")


if __name__ == "__main__":
    asyncio.run(main())
