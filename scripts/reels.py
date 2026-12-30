"""카드 발행이 끝난 회차를 세로 영상으로 만들어 인스타 릴스와 유튜브 쇼츠에 올린다.

python3 scripts/reels.py            카드가 발행됐고 아직 영상이 없는 회차를 올린다
    환경 변수 FOLDERS에 회차 폴더를 띄어 적으면 시각과 상관없이 그 회차만 올린다
python3 scripts/reels.py list       올릴 회차만 출력한다
python3 scripts/reels.py check <폴더>  영상을 만들고 연결을 확인한다. 게시하지 않는다

결과는 posts/<회차>/reel.json에 플랫폼별로 남긴다. 한쪽이 실패해도 다른 쪽은 올리고, 다시 실행하면 빠진 쪽만 올린다.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import yt
from ig import ApiError, call, find_account
from publish import KST, slot

LATE = timedelta(hours=4)
START = datetime(2026, 12, 28, tzinfo=KST)  # 이 시각 이후 회차부터 올린다
BRANCH = "reels-media"  # 인스타그램이 읽어 갈 영상을 잠깐 두는 브랜치. 매번 덮어써서 저장소가 커지지 않는다


def record(folder):
    path = folder / "reel.json"
    return json.loads(path.read_text()) if path.exists() else {}


def save(folder, **values):
    (folder / "reel.json").write_text(json.dumps({**record(folder), **values}, ensure_ascii=False))


def waiting(now):
    wanted = {"instagram"} | (set() if yt.missing() else {"youtube"})
    named = {Path(f).name for f in os.environ.get("FOLDERS", "").split()}  # 사람이 직접 고른 회차
    found = []
    for done in Path("posts").glob("*/posted.json"):
        at = slot(done.parent)
        chosen = done.parent.name in named if named else at and at >= START and now - LATE <= at <= now
        if at and chosen and wanted - set(record(done.parent)):
            found.append((at, done.parent))
    return [folder for _, folder in sorted(found)]


def host(video):
    """영상을 공개 주소에 둔다. 부모 없는 커밋 하나로 브랜치를 덮어쓴다."""
    def git(*args, data=None):
        return subprocess.run(["git", *args], input=data, check=True, capture_output=True, text=True).stdout.strip()
    blob = git("hash-object", "-w", str(video))
    tree = git("mktree", data=f"100644 blob {blob}\tvideo.mp4\n")
    commit = git("-c", "user.name=github-actions", "-c", "user.email=github-actions@users.noreply.github.com",
                 "commit-tree", tree, "-m", "Current reel video")
    git("push", "--force", "origin", f"{commit}:refs/heads/{BRANCH}")
    return f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{commit}/video.mp4"


def container(base, uid, url, caption):
    from video import THUMB
    for n, pause in enumerate((20, 60, 0), 1):
        try:
            made = call(base, f"{uid}/media", media_type="REELS", video_url=url, caption=caption, share_to_feed="true", thumb_offset=str(int(THUMB * 1000)))["id"]
            for _ in range(40):
                status = call(base, f"{made}?fields=status_code,status")
                if status["status_code"] == "FINISHED":
                    return made
                if status["status_code"] in ("ERROR", "EXPIRED"):
                    raise ApiError(f"영상 처리 실패: {status}")
                time.sleep(15)
            raise ApiError("영상 처리 시간 초과")
        except ApiError as e:
            print(f"릴스 {n}번째 등록 실패: {e}", flush=True)
            last = e
            time.sleep(pause)
    raise last


def already_reel(folder, base, uid, caption):
    recent = call(base, f"{uid}/media?fields=id,caption,permalink,media_product_type&limit=20").get("data", [])
    same = next((m for m in recent if m.get("media_product_type") == "REELS" and m.get("caption", "").strip() == caption), None)
    if same:
        save(folder, instagram={"id": same["id"], "permalink": same.get("permalink", "")})
    return bool(same)


def instagram(folder, url, caption):
    base, uid = find_account()
    if already_reel(folder, base, uid, caption):
        return
    ready = container(base, uid, url, caption)
    try:
        posted = {"id": call(base, f"{uid}/media_publish", creation_id=ready)["id"]}  # 중복을 막기 위해 이 요청은 다시 보내지 않는다
    except ApiError as e:  # 오류를 돌려주고도 실제로는 올라간 적이 있다
        print("릴스 발행 요청에 오류가 왔습니다. 실제로 올라갔는지 확인합니다:", e, flush=True)
        time.sleep(30)
        if already_reel(folder, base, uid, caption):
            return
        raise
    save(folder, instagram=posted)
    try:
        posted["permalink"] = call(base, f"{posted['id']}?fields=permalink")["permalink"]
        save(folder, instagram=posted)
    except (ApiError, KeyError) as e:
        print("릴스 주소 확인 실패:", e)


def youtube(folder, video, caption):
    channel = yt.Channel()
    title, description, tags = yt.texts(caption)
    vid = channel.find(title)
    if not vid:
        made = channel.upload(video, title, description, tags)
        vid, privacy = made["id"], made.get("status", {}).get("privacyStatus")
        if privacy != "public":
            print(f"주의: 유튜브가 공개가 아닌 {privacy} 상태로 올렸습니다.")
    save(folder, youtube={"id": vid, "permalink": f"https://www.youtube.com/shorts/{vid}"})


def run(folder):
    from video import make
    caption, done, errors = (folder / "caption.txt").read_text(encoding="utf-8").strip(), record(folder), []
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "video.mp4"
        make(folder, video)
        jobs = {"instagram": lambda: instagram(folder, host(video), caption)}
        if yt.missing():
            print("유튜브 시크릿이 없어 쇼츠는 건너뜁니다:", ", ".join(yt.missing()))
        else:
            jobs["youtube"] = lambda: youtube(folder, video, caption)
        for name, job in jobs.items():
            if name in done:
                continue
            try:
                job()
                print("발행 완료:", folder, name, record(folder)[name], flush=True)
            except (Exception, SystemExit) as e:  # 한쪽이 실패해도 다른 쪽은 올린다
                errors.append(f"{folder} {name}: {type(e).__name__} {e}")
    return errors


def check(folder):
    from video import make
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "video.mp4"
        make(folder, video)
        try:
            base, uid = find_account()
            container(base, uid, host(video), "check")
            print("인스타 릴스: 영상 등록까지 확인했습니다. 게시하지 않았습니다.")
        except (ApiError, SystemExit, subprocess.CalledProcessError) as e:
            problems.append(f"인스타 릴스: {e}")
    if yt.missing():
        problems.append("유튜브: 시크릿이 없습니다: " + ", ".join(yt.missing()))
    else:
        try:
            yt.Channel()
            print(f"유튜브: {yt.HANDLE} 채널 연결을 확인했습니다. 올리지 않았습니다.")
        except yt.YouTubeError as e:
            problems.append(f"유튜브: {e}")
    return problems


def main():
    args = sys.argv[1:]
    if args[:1] == ["check"] and len(args) == 2:
        errors = check(Path(args[1]))
    else:
        todo = waiting(datetime.now(KST))
        print("올릴 회차:", " ".join(f.name for f in todo) or "없음")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"folders={' '.join(f.as_posix() for f in todo)}\n")
        errors = [] if args == ["list"] else [e for folder in todo for e in run(folder)]
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    main()
