# -*- coding: utf-8 -*-
"""
경인기독교신문(smallact.kr) 스튜디오 아나운서 고음질 음성(MP3) 생성기 v2.0
- Google Gemini 3.8 Flash TTS (gemini-3.8-flash-tts) + 서울 한국어 스튜디오 성우 4인 자동 배정
  · 뉴스 보도 여성 앵커 (ko-kr-podcaster-7): 문화·복지, 사회·민생, 사회·경인, 국제
  · 경제·법조·정치 남성 앵커 (ko-kr-podcaster-9): 경제·산업, 법조·인권, 정치, 탐사·기획
  · 사설·주필 칼럼·종교 묵상 원로 남성 내레이터 (ko-kr-podcaster-3): 사설·오피니언, 종교·교계, 주필 글
  · 희망·위로·도서 여성 내레이터 (ko-kr-storyteller-9): 희망·위로, 문화·도서
- 자연스러운 방송 호흡 대본 전처리 + 방송 표준 음량 정규화(-16 dBFS) + 페이드 마스터링 + 96kbps MP3 인코딩
- 사용법:
    python build_article_audio.py 2026-12-26
    python build_article_audio.py --ids kicn-20261226-001,kicn-20261226-003
    python build_article_audio.py --latest 19
"""
import asyncio
import base64
import io
import json
import math
import os
import pathlib
import re
import struct
import sys
import time
import urllib.error
import urllib.request
import wave

import lameenc
import numpy as np

WEB_DIR = pathlib.Path(__file__).resolve().parent
ARTICLES_FILE = WEB_DIR / "data" / "articles.json"
AUDIO_DIR = WEB_DIR / "assets" / "audio"
ENV_FILES = [
    pathlib.Path(r"D:\kicn_ai_newsroom\.env"),
    pathlib.Path(r"C:\kicn_ai_newsroom\.env"),
    WEB_DIR.parent / ".env",
]

TTS_MODEL = "gemini-3.8-flash-tts"
TTS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
SAMPLE_RATE = 24000
MP3_BITRATE = 96

# 섹션·장르별 서울 한국어 스튜디오 성우 및 연출 스타일
VOICE_PROFILES = {
    "news_female": {
        "voice": "ko-kr-podcaster-7",
        "label": "서울 여성 뉴스 앵커",
        "style": (
            "Warm, calm, articulate Korean public broadcast news anchor (KBS/CBS radio style). "
            "Natural human breathing and gentle intonation, clear diction, trustworthy and reassuring tone, "
            "never robotic or monotone, comfortable steady pace for older listeners."
        ),
    },
    "news_male": {
        "voice": "ko-kr-podcaster-9",
        "label": "서울 남성 뉴스·경제 앵커",
        "style": (
            "Trustworthy, warm Korean male radio news anchor in his early 40s. "
            "Natural conversational broadcast cadence, clear articulation of numbers and policy terms, "
            "human warmth and steady pacing, zero mechanical tone."
        ),
    },
    "editorial_senior": {
        "voice": "ko-kr-podcaster-3",
        "label": "원로 남성 사설·묵상 내레이터",
        "style": (
            "Warm, thoughtful, deeply resonant veteran Korean male columnist and essay narrator in his late 50s. "
            "Gentle unhurried pauses between reflections, heartfelt sincerity and calm dignity, "
            "like a beloved late-evening Christian radio meditation program."
        ),
    },
    "essay_female": {
        "voice": "ko-kr-storyteller-9",
        "label": "서울 여성 다큐·위로 내레이터",
        "style": (
            "Gentle, reflective, comforting Korean female documentary narrator in her 40s. "
            "Soft natural breathing, warm empathy, calm graceful rhythm without sounding artificial."
        ),
    },
}


def load_api_key() -> str:
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"].strip()
    for env_file in ENV_FILES:
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    if k.strip() == "GEMINI_API_KEY":
                        key = v.strip().strip('"').strip("'")
                        if key:
                            os.environ["GEMINI_API_KEY"] = key
                            return key
    raise RuntimeError("GEMINI_API_KEY를 찾을 수 없습니다.")


def select_voice_profile(article: dict) -> dict:
    section = str(article.get("section", ""))
    author = str(article.get("author", ""))
    title = str(article.get("title", ""))
    badge = str(article.get("badge", ""))
    if "주필" in author or "사설" in section or "오피니언" in section or "종교" in section or "묵상" in badge or "묵상" in title:
        return VOICE_PROFILES["editorial_senior"]
    if "희망" in section or "위로" in section or "도서" in section:
        return VOICE_PROFILES["essay_female"]
    if any(k in section for k in ["경제", "산업", "법조", "인권", "정치", "탐사"]):
        return VOICE_PROFILES["news_male"]
    return VOICE_PROFILES["news_female"]


def clean_for_speech(text: str) -> str:
    s = str(text or "")
    # 출고 메모/확인 필요/괄호 URL 등 기계적 요소 제거
    s = re.sub(r"\*\(※[^)]*\)\*", "", s)
    s = re.sub(r"\(※[^)]*\)", "", s)
    s = re.sub(r"\[확인 필요[^\]]*\]", "", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"\[사설\]\s*", "오늘의 사설입니다. ", s)
    s = re.sub(r"[■◆●•▲▶★✦※①②③④⑤⑥⑦⑧⑨]", " ", s)
    s = re.sub(r"[*#`<>「」『』\[\]]", " ", s)
    s = re.sub(r"\s*—\s*", ", ", s)
    s = re.sub(r"\s*·\s*", ", ", s)
    s = re.sub(r"…", ". ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def build_chunks(article: dict, max_chars: int = 620) -> list:
    """기사를 자연스러운 방송 대본 청크 리스트로 구성합니다."""
    section = str(article.get("section", ""))
    title = clean_for_speech(article.get("title", ""))
    lead = clean_for_speech(article.get("lead", ""))
    body = article.get("body") or []
    if isinstance(body, str):
        body = [p.strip() for p in body.split("\n\n") if p.strip()]

    if "사설" in section or "오피니언" in section:
        intro = f"경인기독교신문 논설위원실입니다. {title}."
        outro = "지금까지 경인기독교신문 사설을 전해드렸습니다."
    elif "종교" in section and ("묵상" in str(article.get("badge", "")) or "주필" in str(article.get("author", ""))):
        intro = f"경인기독교신문 행간 묵상입니다. {title}."
        outro = "지금까지 경인기독교신문과 함께하는 오늘의 묵상이었습니다."
    else:
        intro = f"경인기독교신문입니다. {title}."
        outro = "이상 경인기독교신문에서 전해드렸습니다."

    paragraphs = [intro]
    if lead:
        paragraphs.append(lead)
    for p in body:
        cp = clean_for_speech(p)
        if cp and cp != lead:
            paragraphs.append(cp)
    paragraphs.append(outro)

    # max_chars 이내로 자연스럽게 묶기
    chunks = []
    buf = ""
    for para in paragraphs:
        if not buf:
            buf = para
        elif len(buf) + len(para) + 2 <= max_chars:
            buf = buf + "\n\n" + para
        else:
            chunks.append(buf)
            buf = para
    if buf:
        chunks.append(buf)
    return chunks


def build_script(article: dict) -> str:
    return "\n\n".join(build_chunks(article))


def _call_gemini_tts_chunk(text: str, voice_id: str, style: str, api_key: str, retries: int = 3) -> bytes:
    payload = {
        "model": TTS_MODEL,
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{
                    "type": "speech_metadata",
                    "style": style,
                }],
            }],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {
            "speech_config": [{"voice": voice_id}],
        },
    }
    raw_body = json.dumps(payload).encode("utf-8")
    last_err = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            TTS_ENDPOINT,
            data=raw_body,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for step in data.get("steps", data.get("outputs", [])):
                    if isinstance(step, dict):
                        if step.get("type") == "audio" and step.get("data"):
                            return base64.b64decode(step["data"])
                        for c in step.get("content", []):
                            if isinstance(c, dict) and c.get("type") == "audio" and c.get("data"):
                                return base64.b64decode(c["data"])
                raise RuntimeError("Gemini TTS 응답에 오디오 데이터가 없습니다.")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, RuntimeError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(2.5 * attempt)
    raise RuntimeError(f"Gemini TTS 실패: {last_err}")


def _wav_bytes_to_float_array(wav_bytes: bytes) -> tuple:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError(f"Unsupported sample width: {sw}")
    arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr, sr


def _master_and_encode_mp3(segments: list, sr: int, out_path: pathlib.Path):
    """단락 간 자연 호흡 무음 + DC 오프셋 제거 + 방송 음량 정규화(-16dBFS) + 소프트 리미팅 + MP3 인코딩"""
    lead_sil = np.zeros(int(sr * 0.30), dtype=np.float32)
    pause_sil = np.zeros(int(sr * 0.48), dtype=np.float32)
    tail_sil = np.zeros(int(sr * 0.65), dtype=np.float32)

    pieces = [lead_sil]
    for i, seg in enumerate(segments):
        # 각 청크 미세 클릭 방지 (10ms 페이드 인/아웃)
        fade_n = min(int(sr * 0.012), len(seg) // 4)
        if fade_n > 1:
            ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
            seg = seg.copy()
            seg[:fade_n] *= ramp
            seg[-fade_n:] *= ramp[::-1]
        pieces.append(seg)
        if i < len(segments) - 1:
            pieces.append(pause_sil)
    pieces.append(tail_sil)

    audio = np.concatenate(pieces)
    # DC 오프셋 제거
    audio = audio - np.mean(audio)

    # 방송 표준 RMS 정규화 (목표 -16 dBFS ≈ 0.1585)
    active = audio[np.abs(audio) > 0.01]
    rms = float(np.sqrt(np.mean(active ** 2))) if len(active) > 100 else float(np.sqrt(np.mean(audio ** 2)))
    if rms > 1e-5:
        target_rms = 10.0 ** (-16.0 / 20.0)
        gain = min(target_rms / rms, 3.2)
        audio = audio * gain

    # 소프트 탄젠트 리미터 (-1 dBFS ≈ 0.891 천장, 찢어짐/클리핑 완전 방지)
    ceiling = 0.89
    peak = float(np.max(np.abs(audio)))
    if peak > ceiling:
        audio = np.tanh(audio / ceiling) * ceiling

    pcm16 = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16).tobytes()

    enc = lameenc.Encoder()
    enc.set_bit_rate(MP3_BITRATE)
    enc.set_in_sample_rate(sr)
    enc.set_channels(1)
    enc.set_quality(2)  # 고음질
    mp3_data = enc.encode(pcm16) + enc.flush()
    out_path.write_bytes(mp3_data)
    dur_sec = len(audio) / float(sr)
    return len(mp3_data), dur_sec


def synthesize_article(article: dict, out_path: pathlib.Path, api_key: str = None) -> tuple:
    key = api_key or load_api_key()
    prof = select_voice_profile(article)
    chunks = build_chunks(article)
    segments = []
    sr = SAMPLE_RATE
    for ch in chunks:
        wav_bytes = _call_gemini_tts_chunk(ch, prof["voice"], prof["style"], key)
        arr, sr = _wav_bytes_to_float_array(wav_bytes)
        segments.append(arr)
    size, dur = _master_and_encode_mp3(segments, sr, out_path)
    return size, dur, prof["voice"], prof["label"]


async def synth_one(text_or_article, out_path: pathlib.Path):
    """기존 호환성 유지: dict(기사) 또는 str(대본) 모두 지원"""
    if isinstance(text_or_article, dict):
        await asyncio.to_thread(synthesize_article, text_or_article, out_path)
    else:
        api_key = load_api_key()
        prof = VOICE_PROFILES["news_female"]
        def _run():
            wav_bytes = _call_gemini_tts_chunk(str(text_or_article), prof["voice"], prof["style"], api_key)
            arr, sr = _wav_bytes_to_float_array(wav_bytes)
            _master_and_encode_mp3([arr], sr, out_path)
        await asyncio.to_thread(_run)


def main():
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    articles = json.loads(ARTICLES_FILE.read_text(encoding="utf-8"))
    api_key = load_api_key()

    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "--ids":
        wanted = {x.strip() for x in args[1].split(",") if x.strip()}
        targets = [a for a in articles if a.get("id") in wanted]
    elif len(args) >= 2 and args[0] == "--latest":
        n = int(args[1])
        targets = articles[:n]
    else:
        target_date = args[0] if args else "2026-12-26"
        targets = [a for a in articles if str(a.get("date", "")) == target_date]

    if not targets:
        print("대상 기사가 없습니다.")
        return

    print(f"🎙️ Gemini 3.8 Studio TTS 업그레이드 시작: {len(targets)}건")
    ok_cnt = 0
    for idx, a in enumerate(targets, 1):
        aid = a["id"]
        out_mp3 = AUDIO_DIR / f"{aid}.mp3"
        try:
            size, dur, vid, vlabel = synthesize_article(a, out_mp3, api_key)
            if size < 4096:
                raise RuntimeError(f"MP3 크기 이상: {size} bytes")
            a["audio"] = f"assets/audio/{aid}.mp3"
            a["audioVoice"] = f"{vlabel} ({vid} · Gemini 3.8 Studio)"
            ok_cnt += 1
            print(f"[{idx:02d}/{len(targets):02d}] OK {aid}.mp3 | {size/1024:,.0f} KB | {dur:.1f}s | {vlabel} ({vid})")
        except Exception as exc:
            print(f"[{idx:02d}/{len(targets):02d}] FAIL {aid}: {exc}")

    ARTICLES_FILE.write_text(json.dumps(articles, ensure_ascii=False, indent=2), encoding="utf-8")
    total_mb = sum((AUDIO_DIR / f"{a['id']}.mp3").stat().st_size for a in targets if (AUDIO_DIR / f"{a['id']}.mp3").exists()) / (1024 * 1024)
    print(f"STUDIO_AUDIO_DONE: ok={ok_cnt}/{len(targets)} total_size={total_mb:.2f}MB")


if __name__ == "__main__":
    main()
