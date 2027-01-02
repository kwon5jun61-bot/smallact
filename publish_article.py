# -*- coding: utf-8 -*-
"""
경인기독교신문 독립 홈페이지(kicn.kr) 발행인 최종 승인(Approve) 송고 시스템
- AI 기자단이 작성한 기사는 절대 자동 게시되지 않고 data/pending_articles.json(승인 대기함)에만 저장됩니다.
- 발행인(권오준 바오로 주필)의 명시적 승인(approve) 명령이 실행된 기사만 data/articles.json 및 index.html에 정식 송고됩니다.

사용법:
  1) 승인 대기 목록 보기:   python publish_article.py list
  2) 발행인 최종 승인 송고: python publish_article.py approve <기사ID>
  3) 승인 완료본 화면 반영: python publish_article.py sync
"""
import datetime
import json
import re
import sys
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
DATA_FILE = WEB_DIR / "data" / "articles.json"
PENDING_FILE = WEB_DIR / "data" / "pending_articles.json"
INDEX_FILE = WEB_DIR / "index.html"


def load_json(path: Path) -> list:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: list):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def update_masthead_date(html: str) -> str:
    """상단 날짜(#today-date)를 한국시간(KST) 오늘 날짜로 갱신합니다."""
    kst = datetime.timezone(datetime.timedelta(hours=9))
    now = datetime.datetime.now(kst)
    weekdays = ["월", "화", "수", "목", "금", "토", "일"]
    today_label = f"{now.year}년 {now.month}월 {now.day}일 ({weekdays[now.weekday()]})"
    return re.sub(
        r'(<div id="today-date"[^>]*>).*?(</div>)',
        lambda m: f"{m.group(1)}{today_label}{m.group(2)}",
        html,
        count=1,
        flags=re.S,
    )


def ensure_recent_audio(max_recent: int = 10):
    """최근 기사(상위 max_recent건)에 자연스러운 Neural AI 아나운서 MP3가 누락되지 않도록 자동 생성합니다."""
    articles = load_json(DATA_FILE)
    missing_dates = []
    for a in articles[:max_recent]:
        if a.get("status", "approved") != "approved":
            continue
        aud = a.get("audio") or ""
        if not aud or not (WEB_DIR / aud.lstrip("/")).exists():
            d = str(a.get("date") or "")
            if d and d not in missing_dates:
                missing_dates.append(d)
    if not missing_dates:
        return
    import subprocess
    for d in missing_dates:
        print(f"🎙️ 자연스러운 AI 아나운서 음성(MP3) 자동 보완 생성 중 ({d})...")
        subprocess.run([sys.executable, str(WEB_DIR / "build_article_audio.py"), d], cwd=str(WEB_DIR), check=False)


def sync_index(auto_push: bool = True):
    """승인 완료된 articles.json 만 index.html에 반영합니다."""
    try:
        ensure_recent_audio(max_recent=10)
    except Exception as exc:
        print(f"⚠️ AI 음성 자동 보완 중 경고: {exc}")
    articles = load_json(DATA_FILE)
    approved = [a for a in articles if a.get("status", "approved") == "approved"]
    html = INDEX_FILE.read_text(encoding="utf-8")
    inline = json.dumps(approved, ensure_ascii=False)
    new_html = re.sub(
        r"const FALLBACK_ARTICLES = .*?;\r?\n",
        lambda m: f"const FALLBACK_ARTICLES = {inline};\n",
        html,
        count=1,
    )
    new_html = update_masthead_date(new_html)
    INDEX_FILE.write_text(new_html, encoding="utf-8")
    try:
        import generate_feeds
        generate_feeds.run_all()
    except Exception as exc:
        print(f"⚠️ 정적 기사·사이트맵·RSS 갱신 중 경고: {exc}")
    try:
        import update_home_static
        update_home_static.update_home(WEB_DIR)
    except Exception as exc:
        print(f"⚠️ 홈 정적 SEO 갱신 중 경고: {exc}")
    print(f"✅ 발행인 승인 기사 {len(approved)}건을 홈페이지(index.html) 및 기사 정적 페이지·사이트맵·RSS에 반영했습니다.")
    if auto_push:
        try:
            import git_auto_sync
            ok, msg = git_auto_sync.sync_to_github(interactive=False)
            print(msg if ok else f"ℹ️ GitHub 자동 푸시 대기: {msg}")
        except Exception as exc:
            print(f"⚠️ GitHub 자동 동기화 중 경고: {exc}")


def list_pending():
    pending = load_json(PENDING_FILE)
    if not pending:
        print("📭 현재 발행인 승인 대기 중인 기사가 없습니다.")
        return
    print(f"📋 발행인(권오준 주필) 승인 대기 기사 ({len(pending)}건):")
    for a in pending:
        print(f"  - [{a.get('id')}] ({a.get('section')}) {a.get('title')} / 작성: {a.get('author')}")


def approve_article(article_id: str):
    pending = load_json(PENDING_FILE)
    target = next((a for a in pending if a.get("id") == article_id), None)
    if not target:
        print(f"❌ 대기함에서 기사 ID '{article_id}'를 찾지 못했습니다.")
        return
    pending = [a for a in pending if a.get("id") != article_id]
    target["status"] = "approved"
    target["approved_by"] = "권오준 발행인·주필"
    target["approved_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    articles = load_json(DATA_FILE)
    articles.insert(0, target)
    save_json(PENDING_FILE, pending)
    save_json(DATA_FILE, articles)
    sync_index()
    print(f"🎉 발행인 승인 완료 및 송고 반영: [{article_id}] {target.get('title')}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list":
        list_pending()
    elif cmd == "approve" and len(sys.argv) >= 3:
        approve_article(sys.argv[2])
    elif cmd == "sync":
        sync_index()
    else:
        print("사용법: python publish_article.py [list | approve <기사ID> | sync]")
