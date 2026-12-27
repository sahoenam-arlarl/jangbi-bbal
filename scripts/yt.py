"""유튜브 API 공통 코드. 토큰은 절대 출력하지 않는다."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

HANDLE = "@life_is_itembbal"  # 이 채널이 아니면 올리지 않는다
CLIENT_ID = "275193004956-i1hh0ugd1bukm7a6o4flbv67ipqd05pj.apps.googleusercontent.com"  # 구글 프로젝트 arlarl-youtube. 공개되어도 되는 값
KEYS = ("YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
API = "https://www.googleapis.com"


class YouTubeError(Exception):
    pass


def missing():
    return [k for k in KEYS if not os.environ.get(k, "").strip()]


def send(url, data=None, headers=None, method=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read()
            return res.headers, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:400]
        for k in KEYS:
            if os.environ.get(k, "").strip():
                body = body.replace(os.environ[k].strip(), "***")
        raise YouTubeError(f"{urllib.parse.urlparse(url).path}: {e.code} {body}") from None
    except urllib.error.URLError as e:
        raise YouTubeError(f"{urllib.parse.urlparse(url).path}: 연결 실패 {e.reason}") from None


class Channel:
    def __init__(self):
        secret, refresh = (os.environ[k].strip() for k in KEYS)
        form = {"client_id": CLIENT_ID, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"}
        self.auth = {"Authorization": "Bearer " + send("https://oauth2.googleapis.com/token", urllib.parse.urlencode(form).encode())[1]["access_token"]}
        items = self.get("channels", part="snippet,contentDetails", mine="true").get("items", [])
        seen = [c["snippet"].get("customUrl", "?") for c in items]
        mine = [c for c in items if c["snippet"].get("customUrl", "").lower() == HANDLE]
        if not mine:
            raise YouTubeError(f"이 토큰은 {HANDLE} 채널의 것이 아닙니다. 보이는 채널: {seen or '없음'}. 권한을 줄 때 이 채널을 골라 토큰을 다시 만드세요.")
        self.uploads = mine[0]["contentDetails"]["relatedPlaylists"]["uploads"]

    def get(self, path, **params):
        return send(f"{API}/youtube/v3/{path}?{urllib.parse.urlencode(params)}", headers=self.auth)[1]

    def find(self, title):
        """최근 올린 영상 가운데 제목이 같은 것의 번호. 중복 업로드를 막는다."""
        try:
            items = self.get("playlistItems", part="snippet", playlistId=self.uploads, maxResults=20).get("items", [])
        except YouTubeError as e:
            if ": 404 " in str(e):  # 아직 올린 영상이 없는 채널
                return None
            raise
        return next((i["snippet"]["resourceId"]["videoId"] for i in items if i["snippet"]["title"] == title), None)

    def upload(self, video, title, description, tags):
        meta = {"snippet": {"title": title, "description": description, "tags": tags, "categoryId": "28", "defaultLanguage": "ko"},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        data = video.read_bytes()
        headers, _ = send(f"{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", json.dumps(meta).encode(),
                          {**self.auth, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                           "X-Upload-Content-Length": str(len(data))})
        return send(headers["Location"], data, {**self.auth, "Content-Type": "video/mp4"}, "PUT", 600)[1]


def texts(caption):
    """인스타 본문으로 유튜브 제목, 설명, 태그를 만든다. 꺾쇠는 유튜브가 받지 않는다."""
    clean = caption.replace("<", "〈").replace(">", "〉").strip()
    tags = re.findall(r"#(\S+)", clean)
    first = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", clean.split("\n")[0]).strip()
    return first[:90].strip() + " #shorts", clean, tags
