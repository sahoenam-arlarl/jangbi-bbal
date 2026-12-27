"""발행 결과를 텔레그램으로 알린다. 토큰과 chat id는 절대 출력하지 않는다.

python3 scripts/notify.py        발행 결과 알림. 시크릿이 없거나 전송에 실패해도 오류로 끝나지 않는다.
python3 scripts/notify.py reels  릴스·쇼츠 발행 결과 알림
python3 scripts/notify.py ready  릴스·쇼츠 연결을 마쳤다는 알림. 실패하면 오류로 끝난다.
python3 scripts/notify.py test   연결 확인용 메시지. 실패하면 오류로 끝난다.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ig import USERNAME

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def send(text):
    """성공하면 None, 실패하면 이유를 돌려준다."""
    missing = [n for n, v in (("TELEGRAM_BOT_TOKEN", TOKEN), ("TELEGRAM_CHAT_ID", CHAT)) if not v]
    if missing:
        return "시크릿이 없습니다: " + ", ".join(missing)
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": text}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data, timeout=20):
            return None
    except urllib.error.HTTPError as e:
        hint = {400: "chat id가 틀렸거나 봇에게 먼저 말을 걸지 않았습니다", 401: "봇 토큰이 틀렸습니다",
                403: "봇이 차단됐거나 대화를 시작하지 않았습니다", 404: "봇 토큰이 틀렸습니다"}.get(e.code, "")
        return f"텔레그램 응답 {e.code} {hint}"
    except Exception as e:  # 주소에 토큰이 있으므로 오류 내용은 찍지 않는다
        return f"텔레그램 연결 실패 ({type(e).__name__})"


def diagnose():
    """값은 출력하지 않고 chat id가 왜 안 맞는지만 알려준다."""
    if not CHAT.lstrip("-").isdigit():
        return "TELEGRAM_CHAT_ID에 숫자가 아닌 글자가 있습니다. 숫자만 넣어 주세요."
    if CHAT == TOKEN.split(":")[0]:
        return "TELEGRAM_CHAT_ID에 봇의 번호가 들어 있습니다. 내 chat id를 넣어 주세요."
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/getUpdates", timeout=20) as res:
            updates = json.load(res)["result"]
    except Exception as e:
        return f"봇이 받은 메시지를 확인하지 못했습니다 ({type(e).__name__})"
    chats = {str(m["chat"]["id"]) for u in updates for m in u.values() if isinstance(m, dict) and "chat" in m}
    if not chats:
        return "최근 봇이 받은 메시지가 없습니다. 이 봇의 대화창에서 시작을 누르고 메시지를 보내 주세요."
    return "봇이 받은 대화 중에 이 chat id가 없습니다. 다시 복사해 주세요." if CHAT not in chats else "chat id는 봇이 받은 대화와 일치합니다."


def result_text():
    lines = []
    for folder in os.environ.get("POSTED_FOLDER", "").split():
        topic = json.loads((Path(folder) / "cards.json").read_text(encoding="utf-8"))["topic"]
        link = json.loads((Path(folder) / "posted.json").read_text()).get("permalink", f"https://www.instagram.com/{USERNAME}/")
        lines.append(f"✅ [전자제품] 인스타그램 발행 완료\n{topic}\n{link}")
    if os.environ.get("PUBLISH_OUTCOME") == "failure":
        lines.append(f"⚠️ [전자제품] 인스타그램 발행 실패\n원인 확인: {os.environ.get('RUN_URL', '')}")
    return "\n\n".join(lines) or None  # 새로 발행한 것이 없으면 알리지 않는다


def reels_text():
    lines = []
    for folder in os.environ.get("POSTED_FOLDER", "").split():
        path = Path(folder) / "reel.json"
        done = json.loads(path.read_text()) if path.exists() else {}
        links = [f"{name}: {done[key].get('permalink', '')}" for key, name in (("instagram", "릴스"), ("youtube", "쇼츠")) if key in done]
        if links:
            topic = json.loads((Path(folder) / "cards.json").read_text(encoding="utf-8"))["topic"]
            lines.append("\n".join([f"🎬 [전자제품] 영상 발행 완료\n{topic}", *links]))
    if os.environ.get("PUBLISH_OUTCOME") == "failure":
        lines.append(f"⚠️ [전자제품] 릴스·쇼츠 발행 중 오류\n원인 확인: {os.environ.get('RUN_URL', '')}")
    return "\n\n".join(lines) or None


def main():
    if sys.argv[1:] == ["ready"]:
        problem = send("🎬 [전자제품] 유튜브 쇼츠와 인스타 릴스 발행 준비가 끝났습니다.\n카드가 발행될 때마다 같은 소식이 영상으로도 올라갑니다.")
        sys.exit(problem and f"실패: {problem}")
    if sys.argv[1:] == ["test"]:
        problem = send("🔔 [전자제품] 인스타그램 발행 알림이 연결되었습니다.")
        if problem and TOKEN and CHAT:
            problem += "\n진단: " + diagnose()
        sys.exit(problem and f"실패: {problem}")
    try:
        text = reels_text() if sys.argv[1:] == ["reels"] else result_text()
        print("알릴 내용이 없습니다." if text is None else send(text) or "텔레그램 알림을 보냈습니다.")
    except Exception as e:
        print(f"알림을 건너뜁니다 ({type(e).__name__})")


if __name__ == "__main__":
    main()
