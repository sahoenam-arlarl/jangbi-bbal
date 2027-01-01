"""python3 scripts/render.py <폴더>: cards.json으로 01.jpg, 02.jpg ... (1080x1350)와 caption.txt를 만든다."""
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from ig import USERNAME

W, H = 1080, 1350
FONT = (Path(__file__).resolve().parent.parent / "assets/PretendardVariable.woff2").as_uri()
CHIP = '<rect x="560" y="760" width="460" height="460" rx="36"/><rect x="660" y="860" width="260" height="260" rx="20"/><path d="M640 760V600M740 760V600M840 760V600M940 760V600M640 1220v160M740 1220v160M840 1220v160M940 1220v160M560 840H400M560 940H400M560 1040H400M560 1140H400M1020 840h160M1020 940h160M1020 1040h160M1020 1140h160"/>'
# 배경, 강조색, 글자색, 배경 무늬
THEMES = {
    "전자제품 소식": ("#10131c", "#5ab0ff", "#ffffff", CHIP),
    "삼성전자 소식": ("#0a1f5c", "#7fb8ff", "#ffffff", CHIP),
    "SK하이닉스 소식": ("#3a0d16", "#ff8a4c", "#ffffff", CHIP),
    "삼성·SK하이닉스 소식": ("#1f1440", "#a9a4ff", "#ffffff", CHIP),
    "장비 리뷰": ("#1c1410", "#ff9a3d", "#ffffff", CHIP),
}
CSS = """@font-face{font-family:P;src:url(%s);font-weight:45 920}*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;font-family:P;word-break:keep-all;letter-spacing:-.025em}
.c{width:1080px;height:1350px;position:relative;overflow:hidden;padding:84px;background:var(--bg);color:var(--fg);display:flex;flex-direction:column}
.c>*{position:relative}.c>svg{position:absolute;left:0;top:0;fill:none;stroke:var(--fg);stroke-width:5;opacity:.1}
.top{display:flex;justify-content:space-between;font-size:32px;font-weight:700}.top b{color:var(--ac)}
.main{flex:1;display:flex;flex-direction:column;justify-content:center;min-height:0}
h1{font-size:124px;line-height:1.1;font-weight:850;letter-spacing:-.045em}h2{font-size:78px;line-height:1.2;font-weight:830;letter-spacing:-.04em}
.date{font-size:40px;font-weight:700;color:var(--ac);margin-bottom:26px}
.list{margin-top:60px}.list div{border-top:2px solid color-mix(in srgb,var(--fg) 33%%,transparent);padding:21px 0;font-size:42px;font-weight:650;line-height:1.35;display:flex;gap:28px}.list span{color:var(--ac);font-weight:850;width:34px;flex:none}
.stat{margin-top:44px;display:flex;align-items:baseline;gap:26px;flex-wrap:wrap}.stat b{font-size:142px;line-height:1.05;font-weight:880;color:var(--ac);letter-spacing:-.05em}.stat i{font-style:normal;font-size:38px;font-weight:600}
ul{list-style:none;margin-top:44px}li{font-size:43px;line-height:1.45;font-weight:550;padding-left:38px;position:relative;margin-bottom:20px}li:before{content:"";position:absolute;left:0;top:23px;width:15px;height:15px;background:var(--ac)}
table{margin-top:48px;width:100%%;border-collapse:collapse;font-size:39px;font-weight:600}td,th{padding:20px 8px;border-top:2px solid color-mix(in srgb,var(--fg) 27%%,transparent);text-align:left;font-variant-numeric:tabular-nums}th{color:var(--ac);font-size:32px;border:0}
.shot{position:absolute!important;left:0;top:0;width:1080px;overflow:hidden}.shot img{width:100%%;height:100%%;object-fit:cover;display:block}
.full .shot{height:900px}.full .shot:after{content:"";position:absolute;inset:0;background:linear-gradient(transparent 38%%,color-mix(in srgb,var(--bg) 70%%,transparent) 66%%,var(--bg) 96%%)}
.full .top>*,.full .date{background:var(--bg);padding:10px 20px;align-self:flex-start}
.full .main{justify-content:flex-end;padding-bottom:44px}.full .list{margin-top:36px}.full .list div{padding:15px 0;font-size:39px}.full h1{font-size:116px}
.half .shot{height:640px;border-bottom:14px solid var(--ac)}.half .main{margin-top:548px;justify-content:center}.half .top{position:absolute;left:0;right:0;top:0;padding:40px 48px}
.half .top>*{background:var(--bg);padding:10px 20px}.half h2{font-size:66px}.half .stat{margin-top:18px}.half .stat b{font-size:100px}.half .stat i{font-size:34px}.half ul{margin-top:22px}.half li{font-size:38px;margin-bottom:10px;line-height:1.38}.half li:before{top:19px}
.half table{margin-top:20px;font-size:35px}.half td,.half th{padding:12px 8px}
.foot{display:flex;justify-content:space-between;align-items:flex-end;font-size:23px;font-weight:500;gap:30px}.foot span:last-child{text-align:right;opacity:.8}""" % FONT


def esc(s):
    return html.escape(str(s)).replace("\n", "<br>")


def card(spec, c, n, total, folder):
    if c["type"] == "cover":
        items = "".join(f"<div><span>{i}</span>{esc(t)}</div>" for i, t in enumerate(c["items"], 1))
        main = f'<div class="date">{esc(spec["date"])}</div><h1>{esc(c["title"])}</h1><div class="list">{items}</div>'
    else:
        main = f'<h2>{esc(c["title"])}</h2>'
        if c.get("stat"):
            main += f'<div class="stat"><b>{esc(c["stat"]["value"])}</b><i>{esc(c["stat"]["label"])}</i></div>'
        if c.get("table"):
            rows = c["table"]
            main += "<table><tr>" + "".join(f"<th>{esc(x)}</th>" for x in rows[0]) + "</tr>"
            main += "".join("<tr>" + "".join(f"<td>{esc(x)}</td>" for x in r) + "</tr>" for r in rows[1:]) + "</table>"
        if c.get("points"):
            main += "<ul>" + "".join(f"<li>{esc(p)}</li>" for p in c["points"]) + "</ul>"
    art = f'<svg width="1080" height="1350">{THEMES[spec["category"]][3]}</svg>'
    kind = ""
    if c.get("image"):  # 표지는 화면 전체, 나머지는 위쪽 절반이 사진
        kind = " full" if c["type"] == "cover" else " half"
        art += (f'<div class="shot"><img src="{(folder / c["image"]).as_uri()}" '
                f'style="object-position:{esc(c.get("focus", "50% 50%"))}"></div>')
    note = " · ".join(x for x in (c.get("source") and f"자료 {c['source']}", c.get("credit") and f"사진 {c['credit']}") if x)
    return (f'<section class="c{kind}">{art}'
            f'<div class="top"><b>{esc(spec["category"])}</b><span>{n} / {total}</span></div><div class="main">{main}</div>'
            f'<div class="foot"><span>{esc('@' + USERNAME if USERNAME else '인생은장비빨')}</span><span>{esc(note)}</span></div></section>')


def check(spec, folder):
    """발행 전에 걸러야 할 형식 오류를 모두 모은다."""
    bad = []
    if spec["category"] not in THEMES:
        sys.exit(f"category는 다음 중 하나여야 합니다: {', '.join(THEMES)}")
    if not 2 <= len(spec["cards"]) <= 10:
        bad.append("카드는 2~10장이어야 합니다")
    if spec["cards"][0]["type"] != "cover":
        bad.append("첫 장은 cover여야 합니다")
    bad += [f"{i}장에 source가 없습니다" for i, c in enumerate(spec["cards"], 1) if c["type"] != "cover" and not c.get("source")]
    for i, c in enumerate(spec["cards"], 1):
        if c.get("image") and not (folder / c["image"]).exists():
            bad.append(f"{i}장 사진 파일이 없습니다: {c['image']}")
        if c.get("image") and not (c.get("credit") and c.get("photo_page")):
            bad.append(f"{i}장 사진에 credit과 photo_page가 필요합니다")
        for p in c.get("photos", []):  # 영상에만 쓰는 추가 사진
            if not (p.get("image") and p.get("credit") and p.get("photo_page")) or not (folder / p["image"]).exists():
                bad.append(f"{i}장 photos에는 image, credit, photo_page와 실제 파일이 필요합니다: {p.get('image')}")
    if not spec["cards"][0].get("image"):
        bad.append("표지에는 사진이 있어야 합니다")
    if not spec.get("sources"):
        bad.append("sources에 열어 본 주소가 없습니다")
    if len(re.findall(r"#\S+", spec["caption"])) > 5 or len(spec["caption"]) > 2200:
        bad.append("본문은 2,200자, 해시태그는 5개까지입니다")
    if bad:
        sys.exit("\n".join(bad))


def main():
    folder = Path(sys.argv[1]).resolve()
    spec = json.loads((folder / "cards.json").read_text(encoding="utf-8"))
    check(spec, folder)
    bg, ac, fg, _ = THEMES[spec["category"]]
    n = len(spec["cards"])
    body = "".join(card(spec, c, i, n, folder) for i, c in enumerate(spec["cards"], 1))
    # 넘친 카드는 제목 속성에 적어 두고 아래에서 읽는다
    probe = ("<script>document.fonts.ready.then(()=>{document.body.dataset.over=[...document.querySelectorAll('.main')]"
             ".map((m,i)=>m.scrollHeight>m.clientHeight+2||m.scrollWidth>m.clientWidth+2?i+1:0).filter(Boolean).join(',')||'none'})</script>")
    chrome = next((c for c in map(shutil.which, ("google-chrome", "chromium", "chromium-browser")) if c), None)
    if not chrome:
        sys.exit("Chrome을 찾지 못했습니다.")
    with tempfile.TemporaryDirectory() as tmp:
        page, shot = Path(tmp) / "cards.html", Path(tmp) / "all.png"
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>:root{{--bg:{bg};--ac:{ac};--fg:{fg}}}{CSS}</style><body>{body}{probe}', encoding="utf-8")
        run = [chrome, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files",
               "--virtual-time-budget=4000", f"--window-size={W},{H * n}"]
        dom = subprocess.run([*run, "--dump-dom", page.as_uri()], check=True, capture_output=True, text=True, timeout=120).stdout
        over = re.search(r'data-over="([^"]*)"', dom)
        if not over or over[1] != "none":
            sys.exit(f"글이 카드를 넘칩니다: {over[1] if over else '확인 실패'}장. 문구를 줄이세요.")
        subprocess.run([*run, f"--screenshot={shot}", page.as_uri()], check=True, capture_output=True, timeout=120)
        sheet = Image.open(shot).convert("RGB")
    for old in folder.glob("[0-9][0-9].jpg"):
        old.unlink()
    for i in range(n):
        sheet.crop((0, H * i, W, H * (i + 1))).save(folder / f"{i + 1:02}.jpg", quality=93, subsampling=0)
    (folder / "caption.txt").write_text(spec["caption"].strip() + "\n", encoding="utf-8")
    print(f"{n}장 저장: {folder}")


if __name__ == "__main__":
    main()
