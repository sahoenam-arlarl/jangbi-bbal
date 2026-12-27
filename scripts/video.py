"""python3 scripts/video.py <폴더> <결과.mp4>: cards.json으로 릴스·쇼츠용 세로 영상(1080x1920)을 만든다.

장면마다 사진 여러 장이 바뀌고, 전환과 글자에 맞춰 효과음이 난다. (Chrome, ffmpeg, playwright, numpy 필요)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from playwright.sync_api import sync_playwright

import sound
from ig import USERNAME
from render import CHIP, FONT, THEMES, check, esc

W, H, FPS = 1080, 1920, 30
COVER, OUTRO = 4.0, 3.0
THUMB = 0.7  # 대표 이미지로 쓸 시각(초)

# 아래쪽 약 340px와 오른쪽 약 150px는 인스타·유튜브 버튼과 문구가 덮으므로 글을 두지 않는다
CSS = """@font-face{font-family:P;src:url(%s);font-weight:45 920}*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1920px;overflow:hidden;background:var(--bg);color:var(--fg);font-family:P;word-break:keep-all;letter-spacing:-.03em}
.s{position:absolute;inset:0;overflow:hidden;background:var(--bg);visibility:hidden}
.s>svg{position:absolute;left:0;top:560px;fill:none;stroke:var(--fg);stroke-width:5;opacity:.09}
.stage{position:absolute;left:0;top:0;width:1080px;height:960px;overflow:hidden}
.shot{position:absolute;inset:0;overflow:hidden;visibility:hidden}.shot img{width:100%%;height:100%%;object-fit:cover;display:block}
.flash{position:absolute;inset:0;background:#fff;opacity:0}
.stage:after{content:"";position:absolute;inset:0;background:linear-gradient(rgba(0,0,0,.42),transparent 28%%)}
.bar{position:absolute;left:0;top:960px;height:14px;width:1080px;background:var(--ac);transform-origin:0 50%%}
.credit{position:absolute;right:28px;bottom:22px;font-size:23px;font-weight:600;background:rgba(0,0,0,.62);color:#fff;padding:7px 14px;z-index:3}
.txt{position:absolute;left:72px;top:1010px;width:858px;height:560px}
.fit{transform-origin:0 0}
.ln{overflow:hidden}.ln>span{display:block}
h2{font-size:82px;line-height:1.2;font-weight:850;letter-spacing:-.045em}
.stat{display:flex;align-items:baseline;gap:22px;flex-wrap:wrap;margin-top:18px;transform-origin:0 60%%}
.stat b{font-size:128px;line-height:1.1;font-weight:890;color:var(--ac);letter-spacing:-.05em;white-space:nowrap}.stat i{font-style:normal;font-size:40px;font-weight:650}
.pt{font-size:42px;line-height:1.36;font-weight:600;padding-left:36px;position:relative;margin-top:16px}.pt:before{content:"";position:absolute;left:0;top:20px;width:16px;height:16px;background:var(--ac)}
.row{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;font-size:42px;font-weight:680;padding:13px 4px;border-top:2px solid color-mix(in srgb,var(--fg) 27%%,transparent);font-variant-numeric:tabular-nums;white-space:nowrap}
.row.h{font-size:32px;color:var(--ac);border:0;margin-top:14px;padding-bottom:8px}
.src{font-size:25px;font-weight:550;opacity:.72;margin-top:22px}
.full .stage{height:1920px}.full .stage:after{background:linear-gradient(rgba(0,0,0,.45),transparent 22%%,transparent 38%%,color-mix(in srgb,var(--bg) 82%%,transparent) 62%%,var(--bg) 86%%)}
.full .txt{top:auto;bottom:390px;height:auto}
.full h1{font-size:128px;line-height:1.1;font-weight:880;letter-spacing:-.05em}.full .sub{font-size:44px;font-weight:700;color:var(--ac);margin-bottom:22px}
.full .credit{bottom:auto;top:262px}
.grid{position:absolute;inset:0;display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:1fr;gap:10px;opacity:.5}.grid div{overflow:hidden}.grid img{width:100%%;height:100%%;object-fit:cover;display:block}
.dim{position:absolute;inset:0;background:linear-gradient(color-mix(in srgb,var(--bg) 35%%,transparent),var(--bg) 78%%)}
.cta{display:inline-block;margin-top:44px;background:var(--ac);color:var(--bg);font-size:52px;font-weight:850;padding:24px 38px;transform-origin:0 50%%}
.hud{position:absolute;left:48px;right:48px;top:150px;display:flex;justify-content:space-between;font-size:36px;font-weight:800;z-index:9}.hud b{background:var(--bg);color:var(--ac);padding:11px 22px}.hud span{background:var(--bg);padding:11px 22px}
.prog{position:absolute;left:48px;right:48px;top:124px;display:flex;gap:8px;z-index:9}.prog i{flex:1;height:8px;background:rgba(255,255,255,.35);overflow:hidden}.prog i:before{content:"";display:block;height:100%%;width:100%%;background:#fff;transform-origin:0 50%%;transform:scaleX(var(--p,0))}
""" % FONT

# 시각 t의 화면을 그린다. 같은 t면 항상 같은 화면이 나온다.
JS = """
const $=(q,e=document)=>[...e.querySelectorAll(q)],cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
const out=x=>1-Math.pow(1-cl(x),4),back=x=>{x=cl(x);const c=1.9;return 1+(c+1)*Math.pow(x-1,3)+c*Math.pow(x-1,2)};
const scenes=$('.s').map((e,i)=>({e,...T.scenes[i],shots:$('.shot',e),an:$('[data-at]',e),flash:$('.flash',e)[0],bar:$('.bar',e)[0]}));
const prog=$('.prog i'),num=$('.hud span')[0];
function seek(t){
 scenes.forEach((s,i)=>{
  const on=t>=s.start&&(i==scenes.length-1||t<s.start+s.dur+.36);s.e.style.visibility=on?'visible':'hidden';
  if(!on){s.shots.forEach(x=>x.style.visibility='hidden');return}
  const u=t-s.start;s.e.style.transform=i?`translateY(${(1-out(u/.36))*1920}px)`:'none';
  if(s.bar)s.bar.style.transform=`scaleX(${out((u-.15)/.5)})`;
  let fl=0;
  s.shots.forEach((x,k)=>{
   const a=s.cuts[k],b=s.cuts[k+1]??s.dur+.4,v=u-a,show=v>=0&&u<b+.3;x.style.visibility=show?'visible':'hidden';if(!show)return;
   const m=s.fast?1:(k+i)%3,e=k?out(v/.3):1;
   x.style.transform=m==0?`translateX(${(1-e)*1080}px)`:m==2?`translateX(${(e-1)*1080}px)`:'none';
   if(k&&m==1)fl=Math.max(fl,.75*(1-cl(v/.16)));
   const p=cl(v/(b-a+.3)),z0=+x.dataset.z,dir=k%2?1-p:p,punch=m==1&&k?.22*(1-out(v/.35)):0;
   x.firstChild.style.transform=`scale(${z0+.11*dir+punch})`;x.firstChild.style.transformOrigin=x.dataset.f;
  });
  if(s.flash)s.flash.style.opacity=fl;
  s.an.forEach(x=>{const v=u-x.dataset.at,k=x.dataset.k;
   if(k=='line')x.style.transform=`translateY(${(1-out(v/.4))*112}%)`;
   if(k=='slam'){x.style.opacity=cl(v/.1);x.style.transform=`scale(${1+.7*(1-out(v/.28))})`}
   if(k=='hook')x.style.transform=`scale(${1+.16*(1-out(v/.35))})`;
   if(k=='pop'){x.style.opacity=cl(v/.12);x.style.transform=`scale(${.6+.4*back(v/.32)})`}
   if(k=='in'){x.style.opacity=cl(v/.18);x.style.transform=`translateX(${(1-out(v/.35))*-70}px)`}
  });
 });
 const i=scenes.findLastIndex(s=>t>=s.start);
 prog.forEach((p,k)=>p.style.setProperty('--p',k<i?1:k>i?0:cl((t-scenes[i].start)/scenes[i].dur)));
 num.style.visibility=i>0&&i<=T.news?'visible':'hidden';num.textContent=i+' / '+T.news;
}
async function boot(){
 await document.fonts.ready;await Promise.all($('img').map(x=>x.decode()));
 return $('.fit').map((f,i)=>{const p=f.parentElement;if(!p.closest('.s:not(.full)'))return f.scrollWidth>p.clientWidth+2?0:1;
  let z=1;while(z>.5&&(f.offsetHeight*z>p.clientHeight||f.scrollWidth*z>p.clientWidth+2)){z-=.02;f.style.width=p.clientWidth/z+'px';f.style.transform=`scale(${z})`}return z});
}
"""


def half(x):
    return round(x * 2) / 2


def shots_of(card, least=3):
    """카드의 사진 목록. 모자라면 같은 사진을 다른 부분으로 확대해 채운다."""
    own = [p for p in [card, *card.get("photos", [])] if p.get("image")]
    shots = [dict(p, zoom=1.0, focus=p.get("focus", "50% 50%")) for p in own]
    for n in range(max(0, least - len(shots)) if own else 0):
        p = own[n % len(own)]
        shots.append(dict(p, zoom=1.5, focus=("25% 40%", "78% 62%")[n % 2]))
    return shots


def shot_html(folder, p):
    return (f'<div class="shot" data-z="{p["zoom"]}" data-f="{esc(p["focus"])}">'
            f'<img src="{(folder / p["image"]).as_uri()}" style="object-position:{esc(p["focus"])}">'
            f'<div class="credit">{esc(p["credit"])}</div></div>')


def lines(text, at, kind="line", gap=0.12):
    return "".join(f'<div class="ln"><span data-k="{kind}" data-at="{at + i * gap:.2f}">{esc(x)}</span></div>' for i, x in enumerate(text.split("\n")))


def build(spec, folder):
    """(본문 HTML, 장면 시간표, 효과음 목록, 전체 길이)를 만든다."""
    cover, news = spec["cards"][0], spec["cards"][1:]
    html, scenes, fx, t = [], [], [], 0.0
    svg = f'<svg width="1080" height="1360">{CHIP}</svg>'

    # 표지: 첫 화면부터 제목이 보이고, 뒤에서 오늘의 사진이 빠르게 넘어간다
    flips = [shots_of(cover, 1)[0]] + [shots_of(c, 1)[-1] for c in news if c.get("image")] + [s for c in news for s in shots_of(c, 1)[:1]]
    unique = list({p["image"]: p for p in flips}.values())[:7]
    step = 0.25 if len(unique) > 5 else 0.5
    cuts = [0.0] + [1.0 + step * i for i in range(len(unique) - 1)]
    html.append(f'<section class="s full"><div class="stage">{"".join(shot_html(folder, p) for p in unique)}<div class="flash"></div></div>'
                f'<div class="txt"><div class="fit"><div class="sub">{esc(spec["date"])}</div>'
                f'<h1 data-k="hook" data-at="0" style="transform-origin:0 0">{esc(cover["title"])}</h1></div></div></section>')
    scenes.append({"start": 0, "dur": COVER, "cuts": cuts, "fast": True})
    fx += [(0, "impact", 1.0, 0), (0, "swish", 0.7, 0), (COVER - 1.0, "riser", 0.75, 0)]
    fx += [(c, "shutter", 0.75, (-0.4, 0.4)[i % 2]) for i, c in enumerate(cuts[1:])]
    t = COVER

    for c in news:
        stat, table, points = c.get("stat"), c.get("table"), c.get("points", [])
        words = c["title"] + (stat["value"] + stat["label"] if stat else "") + "".join(points) + "".join(x for r in table or [] for x in r)
        dur = half(min(9, max(6, 2.5 + len(words) / 13)))
        at, body = 0.3, f'<h2>{lines(c["title"], 0.3)}</h2>'
        at += 0.7
        if stat:
            body += f'<div class="stat" data-k="slam" data-at="{at:.2f}"><b>{esc(stat["value"])}</b><i>{esc(stat["label"])}</i></div>'
            fx += [(t + at + 0.05, "impact", 0.65, 0), (t + at + 0.08, "ding", 0.6, 0.15)]
            at += 0.75
        if table:
            for r, cells in enumerate(table):
                body += f'<div class="row{"" if r else " h"}" data-k="in" data-at="{at:.2f}">{"".join(f"<div>{esc(x)}</div>" for x in cells)}</div>'
                fx.append((t + at, "tick" if r == 0 else "pop", 0.6, 0))
                at += 0.25
            at += 0.25
        for p in points:
            body += f'<div class="pt" data-k="in" data-at="{at:.2f}">{esc(p)}</div>'
            fx.append((t + at, "pop", 0.8, -0.2))
            at += 0.5
        body += f'<div class="src">자료 {esc(c["source"])}</div>'
        shots = shots_of(c)
        cuts = [half(dur * k / len(shots)) for k in range(len(shots))]
        html.append(f'<section class="s">{svg}<div class="stage">{"".join(shot_html(folder, p) for p in shots)}<div class="flash"></div></div>'
                    f'<div class="bar"></div><div class="txt"><div class="fit">{body}</div></div></section>')
        n = len(scenes)
        fx += [(t - 0.12, "whoosh", 0.95, 0), (t + 0.3, "swish", 0.3, -0.3)]
        for k, cut in enumerate(cuts[1:], 1):  # 화면에서 움직이는 방향과 소리를 맞춘다
            kind = (k + n) % 3
            fx.append((t + cut, "shutter", 0.85, 0) if kind == 1 else (t + cut - 0.08, "swish", 0.85, 0.5 if kind == 0 else -0.5))
        scenes.append({"start": t, "dur": dur, "cuts": cuts})
        t += dur

    tiles = list({p["image"]: p for c in news for p in shots_of(c, 1)}.values())[:8]
    tiles = tiles[:len(tiles) // 2 * 2] or tiles
    grid = "".join(f'<div data-k="pop" data-at="{0.2 + i * 0.07:.2f}"><img src="{(folder / p["image"]).as_uri()}"></div>' for i, p in enumerate(tiles))
    html.append(f'<section class="s full"><div class="grid">{grid}</div><div class="dim"></div><div class="txt"><div class="fit">'
                f'<h1>{lines(spec["category"] + chr(10) + "놓치지 않으려면", 0.35)}</h1>'
                f'<div class="cta" data-k="pop" data-at="1">@{esc(USERNAME)}</div></div></div></section>')
    fx += [(t - 0.12, "whoosh", 0.95, 0), (t + 1.0, "pop", 0.9, 0), (t + 1.0, "chime", 0.9, 0)]
    fx += [(t + 0.2 + i * 0.07, "tick", 0.45, 0) for i in range(len(tiles))]
    scenes.append({"start": t, "dur": OUTRO, "cuts": []})
    return "".join(html), scenes, fx, t + OUTRO


def capture(chrome, page_file, out, frames):
    """맡은 번호의 화면을 그림 파일로 저장한다. 여러 개를 동시에 돌린다."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, args=["--no-sandbox", "--allow-file-access-from-files"])
        page = browser.new_page(viewport={"width": W, "height": H})
        page.goto(page_file.as_uri())
        fit = page.evaluate("boot()")
        if min(fit) < 0.7:
            raise ValueError(f"영상에 넣기에 글이 너무 깁니다: {fit}")
        for n in frames:
            page.evaluate(f"seek({n / FPS})")
            page.screenshot(path=out / f"{n:05}.jpg", type="jpeg", quality=92)
        browser.close()


def make(folder, target):
    folder, target = Path(folder).resolve(), Path(target).resolve()
    spec = json.loads((folder / "cards.json").read_text(encoding="utf-8"))
    check(spec, folder)
    bg, ac, fg, _ = THEMES[spec["category"]]
    body, scenes, fx, sec = build(spec, folder)
    timeline = json.dumps({"scenes": scenes, "news": len(scenes) - 2})
    hud = f'<div class="prog">{"<i></i>" * len(scenes)}</div><div class="hud"><b>{esc(spec["category"])}</b><span></span></div>'
    chrome = next((c for c in map(shutil.which, ("google-chrome", "chromium", "chromium-browser")) if c), None)
    if not chrome or not shutil.which("ffmpeg"):
        sys.exit("Chrome과 ffmpeg가 필요합니다.")
    with tempfile.TemporaryDirectory() as tmp:
        page_file, wav = Path(tmp) / "video.html", Path(tmp) / "sound.wav"
        page_file.write_text(f'<!doctype html><meta charset="utf-8"><style>:root{{--bg:{bg};--ac:{ac};--fg:{fg}}}{CSS}</style>'
                             f'<body>{body}{hud}<script>const T={timeline};{JS}</script>', encoding="utf-8")
        sound.mix(wav, sec, fx, spec["category"])
        workers, total = min(4, os.cpu_count() or 1), round(sec * FPS)
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
            list(pool.map(capture, *zip(*((chrome, page_file, Path(tmp), range(w, total, workers)) for w in range(workers)))))
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{tmp}/%05d.jpg", "-i", str(wav),
             "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p", "-af", "loudnorm=I=-15:TP=-2:LRA=11,aresample=48000,alimiter=limit=0.7:level=false:attack=1",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M", "-g", "60", "-flags", "+cgop",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-aac_coder", "fast", "-b:a", "192k", "-ar", "48000", "-ac", "2",
             "-t", str(sec), "-movflags", "+faststart", "-use_editlist", "0", str(target)], check=True)
    print(f"영상 저장: {target} ({sec:.1f}초, {target.stat().st_size / 1e6:.1f}MB)", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    make(sys.argv[1], sys.argv[2])
