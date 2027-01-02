# -*- coding: utf-8 -*-
"""
경인기독교신문(smallact.kr) 전체 기사 Gemini 3.8 Studio TTS 일괄 업그레이드 배치
- 최신 기사부터 역순으로 'Gemini 3.8 Studio' 미적용 기사를 찾아 5건씩 묶어 생성
- 매 묶음(5건) 완료 시마다 publish_article.py sync 로 자동 배포 (중단 시에도 이어받기 가능)
"""
import datetime
import json
import pathlib
import subprocess
import sys

WEB_DIR = pathlib.Path(__file__).resolve().parent
ARTICLES_FILE = WEB_DIR / "data" / "articles.json"
LOG_FILE = WEB_DIR / "audio_upgrade_progress.log"
BATCH_SIZE = 5


def log(msg: str):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_pending_ids() -> list[str]:
    arts = json.loads(ARTICLES_FILE.read_text(encoding="utf-8"))
    pending = []
    for a in arts:
        if a.get("status", "approved") != "approved":
            continue
        voice = str(a.get("audioVoice", ""))
        aud = str(a.get("audio", ""))
        if "Gemini 3.8 Studio" not in voice or not aud or not (WEB_DIR / aud.lstrip("/")).exists():
            pending.append(a["id"])
    return pending


def main():
    pending = get_pending_ids()
    log(f"=== 전체 스튜디오 음성 업그레이드 시작: 잔여 {len(pending)}건 ===")
    done_count = 0
    while pending:
        batch = pending[:BATCH_SIZE]
        ids_arg = ",".join(batch)
        log(f"배치 생성 시작 ({done_count + 1}~{done_count + len(batch)}): {ids_arg}")
        res = subprocess.run(
            [sys.executable, str(WEB_DIR / "build_article_audio.py"), "--ids", ids_arg],
            cwd=str(WEB_DIR),
        )
        if res.returncode != 0:
            log(f"⚠️ 배치 오류 (exit={res.returncode}): {ids_arg} — 다음 배치로 계속 진행")
        else:
            log(f"✅ 배치 음성 생성 완료: {ids_arg} -> smallact.kr 자동 배포 실행")
            subprocess.run(
                [sys.executable, str(WEB_DIR / "publish_article.py"), "sync"],
                cwd=str(WEB_DIR),
                check=False,
            )
        done_count += len(batch)
        # Re-read remaining (excluding ones we just attempted if any failed)
        next_pending = [x for x in get_pending_ids() if x not in batch]
        pending = next_pending

    log(f"=== 전체 스튜디오 음성 업그레이드 완료! (총 처리 시도: {done_count}건) ===")


if __name__ == "__main__":
    main()
