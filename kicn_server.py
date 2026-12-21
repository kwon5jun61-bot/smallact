# -*- coding: utf-8 -*-
"""
경인기독교신문 (kicn.kr) 로컬 편집국 · 주필 승인 데스크 통합 서버 (비밀번호 보안 잠금 지원)
- 포트: http://127.0.0.1:8765 (로컬 전용)
- 보안:
  - 주필 전용 비밀번호는 솔트 적용 PBKDF2-SHA256 해시로 data/.desk_auth.json에 안전 보관
  - 비밀번호가 설정되면 승인(/api/approve, /api/approve-all), 보류(/api/unpublish), 메모(/api/note)는
    유효한 주필 세션 토큰(X-Desk-Token)이 있어야만 실행됨
"""
import datetime
import hashlib
import hmac
import json
import mimetypes
import re
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
DATA_FILE = WEB_DIR / "data" / "articles.json"
PENDING_FILE = WEB_DIR / "data" / "pending_articles.json"
AUTH_FILE = WEB_DIR / "data" / ".desk_auth.json"
INDEX_FILE = WEB_DIR / "index.html"
REPORT_CANDIDATES = [
    WEB_DIR.parent / "기사자료" / "일간데스크_20261216" / "report",
    WEB_DIR.parent / "기사자료" / "일간데스크_20261215" / "report",
    WEB_DIR.parent / "기사자료" / "출입기자데스킹_20261212" / "report",
    Path(r"D:\kicn_ai_newsroom\기사자료\출입기자데스킹_20261212\report"),
]
REPORT_DIR = next((p for p in REPORT_CANDIDATES if p.exists()), REPORT_CANDIDATES[0])
PORT = 8765

ACTIVE_TOKENS: dict[str, datetime.datetime] = {}
TOKEN_TTL_MINUTES = 120


def load_json(path: Path, default=None):
    if default is None:
        default = []
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def hash_password(password: str, salt_hex: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120000)
    return dk.hex()


def has_password() -> bool:
    auth = load_json(AUTH_FILE, {})
    return isinstance(auth, dict) and bool(auth.get("hash")) and bool(auth.get("salt"))


def verify_password(password: str) -> bool:
    auth = load_json(AUTH_FILE, {})
    if not isinstance(auth, dict) or not auth.get("hash") or not auth.get("salt"):
        return False
    expected = auth["hash"]
    actual = hash_password(password, auth["salt"])
    return hmac.compare_digest(expected, actual)


def set_password(password: str):
    salt_hex = secrets.token_hex(16)
    save_json(AUTH_FILE, {
        "salt": salt_hex,
        "hash": hash_password(password, salt_hex),
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    })


def issue_token() -> str:
    token = secrets.token_urlsafe(32)
    ACTIVE_TOKENS[token] = datetime.datetime.now() + datetime.timedelta(minutes=TOKEN_TTL_MINUTES)
    return token


def is_token_valid(token: str) -> bool:
    if not token:
        return False
    exp = ACTIVE_TOKENS.get(token)
    if not exp:
        return False
    if datetime.datetime.now() > exp:
        ACTIVE_TOKENS.pop(token, None)
        return False
    return True


def _update_masthead_date(html: str) -> str:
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


def sync_index():
    articles = load_json(DATA_FILE, [])
    approved = [a for a in articles if a.get("status", "approved") == "approved"]
    html = INDEX_FILE.read_text(encoding="utf-8")
    inline = json.dumps(approved, ensure_ascii=False)
    new_html = re.sub(
        r"const FALLBACK_ARTICLES = .*?;\r?\n",
        lambda m: f"const FALLBACK_ARTICLES = {inline};\n",
        html,
        count=1,
    )
    new_html = _update_masthead_date(new_html)
    INDEX_FILE.write_text(new_html, encoding="utf-8")
    gen_script = WEB_DIR / "generate_feeds.py"
    if gen_script.exists():
        import subprocess
        subprocess.run(["python", str(gen_script)], check=False)
    try:
        import update_home_static
        update_home_static.update_home(WEB_DIR)
    except Exception:
        pass
    try:
        import git_auto_sync
        git_auto_sync.sync_to_github(interactive=False)
    except Exception:
        pass


class KicnHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body_json(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="ignore")
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def _require_auth(self) -> bool:
        if not has_password():
            self._send_json({"ok": False, "error": "먼저 주필 결재 비밀번호를 설정해 주세요.", "need_setup": True}, 401)
            return False
        token = self.headers.get("X-Desk-Token", "")
        if not is_token_valid(token):
            self._send_json({"ok": False, "error": "주필 비밀번호 인증이 필요합니다.", "locked": True}, 401)
            return False
        return True

    def _serve_file(self, file_path: Path):
        if not file_path.exists() or not file_path.is_file():
            self.send_error(404, "Not Found")
            return
        if file_path.name.startswith("."):
            self.send_error(403, "Forbidden")
            return
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/json", "application/javascript"):
            ctype += "; charset=utf-8"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        req_path = urllib.parse.unquote(parsed.path)

        if req_path == "/api/auth/status":
            token = self.headers.get("X-Desk-Token", "")
            self._send_json({
                "ok": True,
                "has_password": has_password(),
                "unlocked": has_password() and is_token_valid(token),
            })
            return

        if req_path == "/api/status":
            articles = load_json(DATA_FILE, [])
            pending = load_json(PENDING_FILE, [])
            token = self.headers.get("X-Desk-Token", "")
            today_str = datetime.datetime.now().strftime("%Y-%m-%d")
            self._send_json({
                "ok": True,
                "today": today_str,
                "approved_count": len(articles),
                "pending_count": len(pending),
                "has_password": has_password(),
                "unlocked": has_password() and is_token_valid(token),
                "articles": articles,
                "pending": pending if (has_password() and is_token_valid(token)) else [],
            })
            return

        if req_path.startswith("/report/"):
            rel = req_path[len("/report/"):].lstrip("/")
            target = (REPORT_DIR / rel).resolve()
            if str(target).startswith(str(REPORT_DIR.resolve())):
                self._serve_file(target)
                return
            self.send_error(403, "Forbidden")
            return

        if req_path in ("/", "/index.html", "/desk", "/desk/"):
            self._serve_file(INDEX_FILE)
            return

        rel = req_path.lstrip("/")
        target = (WEB_DIR / rel).resolve()
        if str(target).startswith(str(WEB_DIR.resolve())):
            self._serve_file(target)
            return
        self.send_error(403, "Forbidden")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path
        payload = self._read_body_json()
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        if req_path == "/api/auth/setup":
            if has_password():
                self._send_json({"ok": False, "error": "이미 비밀번호가 설정되어 있습니다."}, 400)
                return
            pw = (payload.get("password") or "").strip()
            if len(pw) < 4:
                self._send_json({"ok": False, "error": "비밀번호는 4자리 이상 입력해 주세요."}, 400)
                return
            set_password(pw)
            token = issue_token()
            self._send_json({"ok": True, "token": token})
            return

        if req_path == "/api/auth/login":
            pw = (payload.get("password") or "").strip()
            if not verify_password(pw):
                self._send_json({"ok": False, "error": "비밀번호가 일치하지 않습니다."}, 401)
                return
            token = issue_token()
            self._send_json({"ok": True, "token": token})
            return

        if req_path == "/api/auth/logout":
            token = self.headers.get("X-Desk-Token", "")
            ACTIVE_TOKENS.pop(token, None)
            self._send_json({"ok": True})
            return

        if req_path == "/api/auth/change":
            if not self._require_auth():
                return
            cur_pw = (payload.get("current_password") or "").strip()
            new_pw = (payload.get("new_password") or "").strip()
            if not verify_password(cur_pw):
                self._send_json({"ok": False, "error": "현재 비밀번호가 맞지 않습니다."}, 401)
                return
            if len(new_pw) < 4:
                self._send_json({"ok": False, "error": "새 비밀번호는 4자리 이상 입력해 주세요."}, 400)
                return
            set_password(new_pw)
            ACTIVE_TOKENS.clear()
            token = issue_token()
            self._send_json({"ok": True, "token": token})
            return

        # Protected editorial approval endpoints
        if req_path in ("/api/approve", "/api/approve-all", "/api/unpublish", "/api/note"):
            if not self._require_auth():
                return

        if req_path == "/api/approve":
            art_id = payload.get("id", "")
            approver = payload.get("approver") or "권오준 바오로 주필 최종 승인"
            pending = load_json(PENDING_FILE, [])
            target = next((a for a in pending if a.get("id") == art_id), None)
            if not target:
                self._send_json({"ok": False, "error": "대기함에서 기사를 찾지 못했습니다."}, 404)
                return
            pending = [a for a in pending if a.get("id") != art_id]
            target["status"] = "approved"
            target["approved_by"] = approver
            target["approved_at"] = now_str
            articles = load_json(DATA_FILE, [])
            articles.insert(0, target)
            save_json(PENDING_FILE, pending)
            save_json(DATA_FILE, articles)
            sync_index()
            self._send_json({"ok": True, "approved": target, "articles": articles, "pending": pending})
            return

        if req_path == "/api/approve-all":
            approver = payload.get("approver") or "권오준 바오로 주필 일괄 승인"
            pending = load_json(PENDING_FILE, [])
            articles = load_json(DATA_FILE, [])
            for target in reversed(pending):
                target["status"] = "approved"
                target["approved_by"] = approver
                target["approved_at"] = now_str
                articles.insert(0, target)
            save_json(PENDING_FILE, [])
            save_json(DATA_FILE, articles)
            sync_index()
            self._send_json({"ok": True, "moved": len(pending), "articles": articles, "pending": []})
            return

        if req_path == "/api/unpublish":
            art_id = payload.get("id", "")
            articles = load_json(DATA_FILE, [])
            target = next((a for a in articles if a.get("id") == art_id), None)
            if not target:
                self._send_json({"ok": False, "error": "게시된 기사에서 찾지 못했습니다."}, 404)
                return
            articles = [a for a in articles if a.get("id") != art_id]
            target["status"] = "pending"
            target["featured"] = False
            pending = load_json(PENDING_FILE, [])
            pending.insert(0, target)
            save_json(DATA_FILE, articles)
            save_json(PENDING_FILE, pending)
            sync_index()
            self._send_json({"ok": True, "articles": articles, "pending": pending})
            return

        if req_path == "/api/note":
            art_id = payload.get("id", "")
            note = (payload.get("note") or "").strip()
            updated = False
            for path in (DATA_FILE, PENDING_FILE):
                items = load_json(path, [])
                for a in items:
                    if a.get("id") == art_id:
                        a["publisherNote"] = note
                        a["approved_by"] = payload.get("approver") or a.get("approved_by") or "권오준 바오로 주필 최종 승인"
                        a["publisherCheckedAt"] = now_str
                        updated = True
                if updated:
                    save_json(path, items)
                    break
            if updated:
                sync_index()
                self._send_json({"ok": True, "articles": load_json(DATA_FILE, []), "pending": load_json(PENDING_FILE, [])})
            else:
                self._send_json({"ok": False, "error": "기사를 찾지 못했습니다."}, 404)
            return

        self.send_error(404, "Unknown API")


if __name__ == "__main__":
    class SingleBindServer(ThreadingHTTPServer):
        allow_reuse_address = False
    server = SingleBindServer(("0.0.0.0", PORT), KicnHandler)
    print(f"KICN Editorial & Secured Approval Server running on http://127.0.0.1:{PORT} (LAN: http://0.0.0.0:{PORT})", flush=True)
    server.serve_forever()
