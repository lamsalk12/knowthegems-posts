#!/usr/bin/env python3
"""Render a Know The Gems landscape long-form YouTube video (1920x1080, 30 fps, H.264 + AAC).

Usage: gem_video.py SPEC.json OUT.mp4
Needs: playwright (python), ffmpeg, numpy, and the Geist font at ./package/dist/fonts/geist-sans
next to this script (same setup as render_card.py: `npm pack geist && tar xzf geist-*.tgz`).

SPEC.json example:
{
  "name_lines": ["Taylor", "Swift"],          # big name on the opening scene (1-2 lines)
  "first_name": "Taylor",
  "initials": "TS",
  "born": "13 DEC 1989",
  "age": 37,
  "facts": [                                    # 5-7 facts; each is a "text" or a "stat" fact
    {"kick": "WHERE IT STARTED", "title": "Born in West Reading, Pennsylvania",
     "note": "She grew up on a <em>Christmas tree farm</em>."},
    {"kick": "FIRST ALBUM", "stat": "16", "count": true,
     "lead": "years old when her debut album came out in 2006."},
    {"kick": "THE ERAS TOUR", "stat": "$2B+", "lead": "The highest-grossing tour ever.",
     "note": "<em>149 shows</em> across five continents.", "chip": "Sagittarius"}
  ],
  "question": "Which era is your favourite?"
}
Text is HTML-escaped; <em>...</em> marks words shown in the accent colour.
"""
import html, json, os, re, subprocess, sys, tempfile, wave
import numpy as np
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "package/dist/fonts/geist-sans")
FPS, W, H = 30, 1920, 1080
GEM = '<path d="M6 3h12l4 6-10 12L2 9z"/><path d="M2 9h20M9 3l3 18M15 3l-3 18"/>'


def t(s):
    s = html.escape(str(s), quote=False)
    return re.sub(r"&lt;em&gt;(.*?)&lt;/em&gt;", r'<span class="acc">\1</span>', s)


def scene_html(spec):
    out = []
    name = "<br>".join(t(x) for x in spec["name_lines"])
    out.append(f'''<section class="scene row" data-dur="{spec.get("open_dur",6)}">
<div class="ini pop" style="--d:.05s">{t(spec["initials"])}</div>
<div class="col">
<div class="kick in" style="--d:.35s">{t(spec.get("open_kick","BORN TODAY · "+spec["born"]))}</div>
<h1 class="in" style="--d:.55s">{name}</h1>
<div class="lead in" style="--d:.9s">{spec.get("open_lead") or ""}</div>
</div>
</section>''')
    for i, f in enumerate(spec["facts"], 1):
        parts = [f'<div class="num in"><span>{i:02d}</span><div class="kick">{t(f["kick"])}</div></div>']
        if f.get("stat"):
            stat = str(f["stat"])
            size = "" if len(stat) <= 5 else f";font-size:{max(150, int(1300 / len(stat)))}px"
            cnt = f' data-count="{int(stat)}" data-cstart=".15"' if f.get("count") and stat.isdigit() else ""
            parts.append(f'<div class="big pop" style="--d:.15s{size}"{cnt}>{t(stat)}</div>')
            if f.get("lead"):
                parts.append(f'<div class="lead in" style="--d:.5s">{t(f["lead"])}</div>')
        else:
            parts.append(f'<h2 class="in" style="--d:.2s">{t(f["title"])}</h2>')
        if f.get("note"):
            parts.append(f'<div class="card in" style="--d:.7s"><div class="sub">{t(f["note"])}</div></div>')
        if f.get("chip"):
            parts.append(f'<div class="chip in" style="--d:.85s">{t(f["chip"])}</div>')
        out.append(f'<section class="scene" data-dur="{f.get("dur",7)}">' + "\n".join(parts) + "</section>")
    q = t(spec.get("question") or f"What's your favourite {spec['first_name']} moment?")
    out.append(f'''<section class="scene" data-dur="{spec.get("outro_dur",8)}" data-last="1">
<div class="kick in">HAPPY BIRTHDAY</div>
<h1 class="in" style="--d:.2s;font-size:120px">Happy {int(spec["age"])}{ordinal(int(spec["age"]))}, <span class="acc">{t(spec["first_name"])}!</span></h1>
<div class="card in" style="--d:.6s"><div class="lead">{q}</div><div class="sub" style="margin-top:12px">Tell us in the comments.</div></div>
<div class="sub in" style="--d:.9s">More famous birthdays every day at <span style="color:#F8FAFC;font-weight:700">knowthegems.com</span></div>
</section>''')
    return "\n".join(out)


def ordinal(n):
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def page(spec):
    faces = "".join(f"@font-face{{font-family:Geist;font-weight:{w};src:url('file://{FONT_DIR}/Geist-{n}.woff2')}}"
                    for w, n in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold"), (800, "ExtraBold")])
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><style>{faces}
:root{{--bg:#020617;--panel:#0F172A;--line:#1E293B;--mute:#94A3B8;--ink:#F8FAFC;--acc:#34D399}}
*{{box-sizing:border-box}}html,body{{margin:0;background:var(--bg)}}
#stage{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:var(--bg);color:var(--ink);font-family:Geist,sans-serif}}
.bggem{{position:absolute;right:-200px;top:160px;width:900px;height:900px;opacity:.07;animation:drift 60s linear both}}
@keyframes drift{{from{{transform:rotate(-8deg) translateY(0)}}to{{transform:rotate(10deg) translateY(-160px)}}}}
header{{position:absolute;left:120px;right:120px;top:64px;display:flex;justify-content:space-between;align-items:center}}
.brand{{display:flex;align-items:center;gap:16px;font-weight:800;font-size:32px;letter-spacing:4px}}
.pill{{font-size:26px;font-weight:700;color:var(--bg);background:var(--acc);padding:12px 24px;border-radius:999px}}
.bar{{position:absolute;left:120px;right:120px;top:150px;height:8px;border-radius:99px;background:var(--panel)}}
.bar i{{display:block;height:8px;border-radius:99px;background:var(--acc);width:0}}
footer{{position:absolute;left:120px;right:120px;bottom:56px;display:flex;justify-content:space-between;font-size:28px;color:var(--mute)}}
footer b{{color:var(--ink);font-weight:600}}footer .h{{color:var(--acc);font-weight:600}}
.scene{{position:absolute;left:120px;right:120px;top:200px;bottom:130px;display:none;flex-direction:column;justify-content:center;gap:30px;animation:out .45s ease-in both;animation-delay:var(--out)}}
@keyframes out{{from{{opacity:1;transform:none}}to{{opacity:0;transform:translateY(-30px)}}}}
.in{{animation:rise .7s cubic-bezier(.2,.8,.2,1) both;animation-delay:var(--d,0s)}}
@keyframes rise{{from{{opacity:0;transform:translateY(60px)}}to{{opacity:1;transform:none}}}}
.pop{{animation:pop .8s cubic-bezier(.2,.9,.25,1.15) both;animation-delay:var(--d,0s)}}
@keyframes pop{{from{{opacity:0;transform:scale(.7)}}to{{opacity:1;transform:none}}}}
.kick{{font-size:34px;font-weight:600;letter-spacing:6px;color:var(--acc)}}
.num{{display:flex;align-items:center;gap:22px}}
.num span{{font-size:30px;font-weight:800;color:var(--bg);background:var(--acc);width:76px;height:76px;border-radius:20px;display:flex;align-items:center;justify-content:center;flex-shrink:0}}
.row{{flex-direction:row!important;align-items:center;justify-content:flex-start!important;gap:80px!important}}.col{{display:flex;flex-direction:column;gap:28px}}
h1{{margin:0;font-weight:800;font-size:150px;line-height:.95;letter-spacing:-5px}}
h2{{margin:0;font-weight:800;font-size:92px;max-width:1500px;line-height:1.02;letter-spacing:-3px}}
.big{{font-weight:800;font-size:260px;line-height:.9;letter-spacing:-10px;color:var(--acc);transform-origin:left center}}
.sub{{font-size:42px;line-height:1.3;color:var(--mute);font-weight:500}}
.lead{{font-size:54px;max-width:1500px;line-height:1.2;font-weight:700}}
.card{{max-width:1500px;background:var(--panel);border:2px solid var(--line);border-radius:28px;padding:40px 44px}}
.ini{{flex-shrink:0;width:440px;height:470px;border-radius:24px;border:4px solid var(--acc);background:var(--panel);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:190px;color:var(--acc)}}
.chip{{display:inline-flex;align-self:flex-start;font-size:36px;font-weight:700;padding:16px 30px;border-radius:999px;border:2px solid var(--acc);color:var(--acc)}}
.acc{{color:var(--acc)}}
</style></head><body><div id="stage">
<svg class="bggem" viewBox="0 0 24 24" fill="none" stroke="#34D399" stroke-width=".5" stroke-linejoin="round" aria-hidden="true">{GEM}</svg>
<header><div class="brand"><svg width="46" height="46" viewBox="0 0 24 24" fill="none" stroke="#34D399" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true">{GEM}</svg>KNOW THE GEMS</div><div class="pill">{t(spec.get("pill","GEM OF THE DAY"))}</div></header>
<div class="bar"><i id="prog"></i></div>
{scene_html(spec)}
<footer><div>Full profile → <b>{t(spec.get("profile","knowthegems.com"))}</b></div><div class="h">@knowthegems</div></footer>
</div><script>
const scenes=[...document.querySelectorAll('.scene')];
const durs=scenes.map(s=>parseFloat(s.dataset.dur));
const starts=durs.map((d,i)=>durs.slice(0,i).reduce((a,b)=>a+b,0));
const TOTAL=durs.reduce((a,b)=>a+b,0);
scenes.forEach((s,i)=>s.style.setProperty('--out',s.dataset.last?'999s':(durs[i]-.45)+'s'));
function ease(x){{return 1-Math.pow(1-Math.min(Math.max(x,0),1),3)}}
window.setScene=(i,t)=>{{
 scenes.forEach((s,j)=>s.style.display=j===i?'flex':'none');
 const g=starts[i]+t;
 document.getAnimations().forEach(a=>{{a.pause();a.currentTime=(a.effect.target.classList.contains('bggem')?g:t)*1000;}});
 document.getElementById('prog').style.width=(g/TOTAL*100)+'%';
 scenes[i].querySelectorAll('[data-count]').forEach(el=>{{el.textContent=Math.round(parseFloat(el.dataset.count)*ease((t-parseFloat(el.dataset.cstart))/1.1));}});
 const sc=scenes[i];return sc.scrollHeight>sc.clientHeight+2;
}};
window.META={{durs,TOTAL}};
</script></body></html>'''


def music(path, T, sr=44100):
    """Original background track (A - F#m - D - E pad, pluck arpeggio, soft kick)."""
    tt = np.arange(int(sr * T)) / sr
    chords = [[220, 277.18, 329.63], [185, 220, 277.18], [146.83, 220, 293.66], [164.81, 246.94, 329.63]]
    out = np.zeros_like(tt)
    for k in range(int(np.ceil(T / 4))):
        s, e = k * 4, min(k * 4 + 4.6, T); m = (tt >= s) & (tt < e); x = tt[m] - s
        env = np.minimum(1, x / .8) * np.minimum(1, (e - s - x) / .8)
        for f in chords[k % 4]:
            out[m] += .06 * env * (np.sin(2 * np.pi * f * x) + .3 * np.sin(4 * np.pi * f * x + .5))
    for n in range(int(T / .25)):
        s = n * .25; f = chords[int(s // 4) % 4][n % 3] * 2; m = (tt >= s) & (tt < s + 1); x = tt[m] - s
        out[m] += .05 * np.exp(-x * 6) * np.sin(2 * np.pi * f * x)
    for n in range(int(T / .5)):
        s = n * .5; m = (tt >= s) & (tt < s + .25); x = tt[m] - s
        out[m] += .12 * np.exp(-x * 18) * np.sin(2 * np.pi * (55 + 60 * np.exp(-x * 30)) * x)
    out *= np.minimum(1, tt / 1.0) * np.minimum(1, (T - tt) / 1.5)
    d = (out / np.abs(out).max() * .6 * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(d.tobytes())


def main():
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    out_mp4 = os.path.abspath(sys.argv[2])
    work = tempfile.mkdtemp(prefix="gemvideo-")
    hp = os.path.join(work, "gem.html")
    open(hp, "w", encoding="utf-8").write(page(spec))
    files, overflow = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        pg.goto("file://" + hp)
        pg.evaluate("document.fonts.ready"); pg.wait_for_timeout(300)
        meta = pg.evaluate("window.META"); stage = pg.locator("#stage")
        for i, d in enumerate(meta["durs"]):
            if pg.evaluate(f"setScene({i},{min(3,d-.6)})"):
                overflow.append(i)
            pg.evaluate(f"setScene({i},2.5)")
            stage.screenshot(path=os.path.join(os.path.dirname(out_mp4), f"preview_{i:02d}.png"))
            tmp, fin = os.path.join(work, f"s{i:02d}.tmp.mp4"), os.path.join(work, f"s{i:02d}.mp4")
            ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                                   "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                   "-pix_fmt", "yuv420p", "-r", str(FPS), tmp], stdin=subprocess.PIPE)
            for f in range(round(d * FPS)):
                pg.evaluate(f"setScene({i},{f / FPS})")
                ff.stdin.write(stage.screenshot(type="jpeg", quality=92))
            ff.stdin.close()
            if ff.wait() != 0:
                sys.exit(f"ffmpeg failed on scene {i}")
            os.replace(tmp, fin); files.append(fin)
        b.close()
    lst = os.path.join(work, "list.txt")
    open(lst, "w").write("".join(f"file '{f}'\n" for f in files))
    silent, wav = os.path.join(work, "silent.mp4"), os.path.join(work, "music.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent], check=True)
    music(wav, meta["TOTAL"])
    tmp = out_mp4[:-4] + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp], check=True)
    os.replace(tmp, out_mp4)
    print(f"wrote {out_mp4} ({meta['TOTAL']}s); previews preview_NN.png next to it")
    if overflow:
        print("WARNING: text overflows its area in scene(s)", overflow, "- shorten those facts and re-render")


if __name__ == "__main__":
    main()
