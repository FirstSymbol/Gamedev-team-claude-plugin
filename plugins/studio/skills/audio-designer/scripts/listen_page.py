"""One local page where the human listens and decides: equal loudness, takes in a row, seamless loops, music layers on a slider, a verdict and a note per sound.

  python listen_page.py DIR_or_WAV [more ...] --out listen.html --title "Workshop, round 1" [--brief brief.json] [--strings strings.json]

Reads manifest.json of sfx_make.py and music_make.py. The sounds are packed into the page (one file, works offline; music as FLAC when ffmpeg is there).
brief.json: {"SFX_Name": {"name": "shown name", "want": "what it should be", "group": "Doors"}}; sounds of one group stand together under its heading. Two versions of one name (two folders)
keep their own level, text and verdict; "FOLDER/SFX_Name" (as the page shows it) addresses one of them. strings.json: the texts of WORDS in the human's language;
"rest": "" hides that button (a round where the human picks one of several versions), "quieter": "" that slider. With more than one take the human can mark the good ones: judge takes one by one.
"Quieter" turns one sound down, never up, and the verdict carries the number: a sound that is only right 6 dB lower is a finding about its level, not about the sound (G-329).
Layered music plays its stems on a slider; two versions of one piece (same length) switch at the same bar, so they can be compared while they play.
"Copy the verdicts" gives text for the chat: log it with the date (G-329). Equal loudness is on by default, or the louder sound wins; switched off, the
levels are those of the game. Five sounds in a round keep the ear fresh, the script warns above twelve.
"""
import argparse
import base64
import html
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aud as A  # noqa: E402

WORDS = {"lang": "en", "even": "Same loudness for all", "play": "Play", "stop": "Stop", "loop": "Loop", "good": "Good", "fix": "Needs work", "no": "Wrong", "note": "What is wrong or right, in your words",
         "copy": "Copy the verdicts", "copied": "Copied, paste it into the chat", "how": "Headphones are best. Set a comfortable volume once and leave it. Takes of one sound should differ a little and still be the same thing.",
         "takes": "takes", "best": "Good takes", "all": "All in a row", "level": "Intensity", "rest": "All others are good", "quieter": "Quieter"}

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#f5f3ee,#161513);--card:light-dark(#fff,#201e1b);--ink:light-dark(#1f1d1a,#eeeae2);--dim:light-dark(#665f54,#a8a193);--line:light-dark(#d9d2c5,#3b3731);--acc:light-dark(#9c3f1a,#f0935f);--on:light-dark(#fff,#1c130d)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}main{max-width:860px;margin:0 auto;padding:36px 16px 130px}
h1{font-size:28px;line-height:1.2;margin:0 0 8px;text-wrap:balance}h2{font-size:18px;margin:0}h2.group{font-size:22px;margin:34px 0 10px}p{margin:0 0 20px;color:var(--dim);max-width:65ch}section{border-top:1px solid var(--line);padding:18px 0 20px}
small{color:var(--dim);font-size:14px}.want{color:var(--ink);margin:4px 0 0}.row{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:center}
button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:7px 14px;cursor:pointer;min-height:42px;min-width:44px}button:hover{border-color:var(--acc)}
button.wait{opacity:.55}button.on{background:var(--acc);border-color:var(--acc);color:var(--on)}:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
textarea{width:100%;margin-top:10px;font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:9px 11px;min-height:46px;resize:vertical}
label{display:inline-flex;gap:8px;align-items:center}input{accent-color:var(--acc)}input[type=range]{width:min(300px,50vw)}.q{margin-left:auto;color:var(--dim);font-size:14px}.q input[type=range]{width:96px}output{min-width:3.6em}
footer{position:fixed;inset:auto 0 0 0;background:var(--card);border-top:1px solid var(--line);padding:10px 16px;display:flex;flex-wrap:wrap;gap:12px;justify-content:center;align-items:center}
"""

JS = """
const D=JSON.parse(document.getElementById('d').textContent),B={},Q=(s,r=document)=>[...r.querySelectorAll(s)];let C,live=[],turn=0,ask=0,now=null;
const even=()=>document.getElementById('even').checked;
async function buf(id){C=C||new AudioContext({sampleRate:48000});if(C.state=='suspended')await C.resume();if(!B[id])B[id]=await C.decodeAudioData(Uint8Array.from(atob(D[id]),c=>c.charCodeAt(0)).buffer);return B[id]}
function stop(){turn++;now=null;live.forEach(s=>{try{s.stop()}catch(e){}});live=[];Q('button[data-ids].on').forEach(b=>b.classList.remove('on'))}
const down=s=>{const q=Q('[data-q]',s)[0];return q?+q.value:0},bus=s=>{if(!s.bus){s.bus=C.createGain();s.bus.connect(C.destination)}s.bus.gain.value=10**(Math.min(0,down(s))/20);return s.bus};
function voice(b,at,loop,g,off,sec){const s=C.createBufferSource(),v=C.createGain();s.buffer=b;s.loop=loop;v.gain.value=g;s.connect(v).connect(bus(sec));s.start(at,off||0);live.push(s);return [s,v]}
Q('button[data-ids]').forEach(b=>b.onclick=async()=>{if(b.classList.contains('on'))return stop();const me=++ask,sec=b.closest('section'),ids=JSON.parse(b.dataset.ids);b.classList.add('wait');
 const bs=await Promise.all(ids.map(buf));b.classList.remove('wait');if(me!=ask)return;const n=now,g=even()?+sec.dataset.g:1,loop=!!Q('[data-loop].on',sec).length;stop();b.classList.add('on');const my=turn;let t=C.currentTime+.06;
 if(b.dataset.on){const on=JSON.parse(b.dataset.on),r=Q('[data-x]',sec)[0],d=bs[0].duration,off=n&&Math.abs(n.d-d)<.002?(t-n.t)%d:0,vs=bs.map(x=>voice(x,t,true,0,off,sec)[1]);now={t:t-off,d};
  const set=()=>{const v=r.value/100;vs.forEach((n,i)=>{const [a,z]=on[i];n.gain.setTargetAtTime(g*(z>a?Math.max(0,Math.min(1,(v-a)/(z-a))):+(v>=a)),C.currentTime,.12)})};set();r.oninput=set;return}
 let last;bs.forEach(x=>{last=voice(x,t,loop&&bs.length==1,g,0,sec)[0];t+=x.duration+.28});last.onended=()=>{if(my==turn)stop()}});
Q('[data-loop]').forEach(b=>b.onclick=()=>{b.classList.toggle('on');live.forEach(s=>s.loop=b.classList.contains('on'))});
document.getElementById('even').onchange=stop;document.getElementById('stop').onclick=stop;
const key='listen:'+document.title,save=()=>{try{localStorage[key]=JSON.stringify(Object.fromEntries(Q('section').map(s=>[s.dataset.k,[Q('[data-v]',s).findIndex(x=>x.classList.contains('on')),Q('textarea',s)[0].value,Q('[data-t]',s).map(x=>+x.classList.contains('on')),down(s)]])))}catch(e){}};
const tell=q=>q.nextElementSibling.textContent=+q.value?q.value+' dB':'';Q('[data-q]').forEach(q=>q.oninput=()=>{tell(q);if(C)bus(q.closest('section'));save()});
Q('[data-v]').forEach(b=>b.onclick=()=>{Q('[data-v]',b.parentNode).forEach(x=>x!=b&&x.classList.remove('on'));b.classList.toggle('on');save()});Q('[data-t]').forEach(b=>b.onclick=()=>{b.setAttribute('aria-pressed',b.classList.toggle('on'));save()});Q('textarea').forEach(t=>t.oninput=save);
try{const m=JSON.parse(localStorage[key]||'{}');Q('section').forEach(s=>{const [v,t,k,q]=m[s.dataset.k]||[-1,'',[],0];if(v>=0)Q('[data-v]',s)[v].classList.add('on');Q('textarea',s)[0].value=t;Q('[data-t]',s).forEach((b,j)=>{if(k&&k[j]){b.classList.add('on');b.setAttribute('aria-pressed',true)}});Q('[data-q]',s).forEach(r=>{r.value=q||0;tell(r)})})}catch(e){}
document.getElementById('rest').onclick=()=>{Q('section').forEach(s=>{if(!Q('[data-v].on,[data-t].on',s).length&&!Q('textarea',s)[0].value.trim())Q('[data-v]',s)[0].classList.add('on')});save()};
document.getElementById('copy').onclick=async e=>{const L=Q('section').map(s=>{const v=Q('[data-v].on',s)[0],t=Q('textarea',s)[0].value.trim(),k=Q('[data-t].on',s).map(x=>x.textContent).join(', '),q=down(s);return v||t||k||q?'- '+s.dataset.n+': '+(v?v.textContent:'?')+(k?' ['+s.dataset.b+': '+k+']':'')+(q?' ['+s.dataset.w+': '+q+' dB]':'')+(t?' ('+t+')':''):''}).filter(Boolean);
 await navigator.clipboard.writeText(document.title+'\\n'+(L.join('\\n')||'-'));e.target.textContent=e.target.dataset.done};
"""


def packed(path):
    """File as base64: short ones as they are, long ones as FLAC."""
    if os.path.getsize(path) > 1_500_000 and shutil.which("ffmpeg"):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-c:a", "flac", "-sample_fmt", "s16", "-f", "flac", "-"], capture_output=True)
        if r.returncode == 0:
            return base64.b64encode(r.stdout).decode()
    return base64.b64encode(open(path, "rb").read()).decode()


def page(paths, out, title="Sounds", brief="", strings=""):
    w = {**WORDS, **(json.load(open(strings, encoding="utf-8")) if strings else {})}
    brief = json.load(open(brief, encoding="utf-8")) if brief else {}
    items = []
    for p in paths:
        mf = os.path.join(p, "manifest.json")
        if os.path.isdir(p) and os.path.exists(mf):
            items += [(n, [os.path.join(p, r["file"]) for r in m["takes"]], m, p) for n, m in json.load(open(mf, encoding="utf-8")).items()]
        else:
            fs = sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith((".wav", ".ogg", ".flac"))) if os.path.isdir(p) else [p]
            for f in fs:
                m = (A.manifest_of(f) or ("", {}))[1]
                items.append((os.path.splitext(os.path.basename(f))[0], [f], {k: v for k, v in m.items() if k in ("class", "loop", "takes")}, os.path.dirname(f)))
    if not items:
        raise ValueError("no sounds found in " + ", ".join(paths))
    homes = {os.path.abspath(p): os.path.abspath(p).replace("\\", "/").strip("/").split("/") for *_, p in items}

    def home(p):                                                                      # the shortest end of the folder's path that no other folder on the page has
        h = homes[os.path.abspath(p)]
        return next(("/".join(h[-k:]) for k in range(1, len(h)) if sum(q[-k:] == h[-k:] for q in homes.values()) == 1), "/".join(h))
    twice = {n for n, *_ in items if sum(q[0] == n for q in items) > 1}
    todo = []                                                                         # one row per version: two folders may hold sounds of one name
    for n, fs, m, p in items:
        q = [A.loudness(x, sr) | {"mono": x.shape[1] == 1, "s": len(x) / sr} for x, sr, _ in map(A.read, fs)]
        k = f"{home(p)}/{n}"
        todo.append({"n": n, "files": fs, "m": m, "folder": p, "key": k, "lv": max(v[A.metric_of(m, v["s"])] + 3 * v["mono"] for v in q), "room": -1 - max(v["tp"] for v in q), "b": {**brief.get(n, {}), **brief.get(k, {})},
                     "at": min([[*brief].index(v) for v in (k, n) if v in brief], default=999)})
    aim = min(t["lv"] + t["room"] for t in todo)                                      # the loudest level that every sound can reach without clipping
    lost = [k for k in brief if not any(k in (t["n"], t["key"]) for t in todo)]
    if any(b.get("group") for b in brief.values()):
        order = [*dict.fromkeys(b.get("group", "") for b in brief.values())]
        todo.sort(key=lambda t: (order.index(t["b"].get("group", "")) if t["b"].get("group", "") in order else 99, t["at"]))
    shown = [t["b"].get("name", t["n"]) for t in todo]
    data, body, group = {}, [], ""

    def ref(path):
        k = f"a{len(data)}"
        data[k] = packed(path)
        return k
    esc = html.escape
    for t, name in zip(todo, shown):
        n, fs, m, folder, b = t["n"], t["files"], t["m"], t["folder"], t["b"]
        ids = [] if m.get("stems") else [ref(f) for f in fs]
        if b.get("group", "") != group:
            group = b.get("group", "")
            body.append(f"<h2 class=group>{esc(group)}</h2>")
        h = [f'<section data-n="{esc(name + (f" ({home(folder)})" if shown.count(name) > 1 else ""))}" data-k="{esc(t["key"])}" data-b="{esc(w["best"])}" data-w="{esc(w["quieter"] or "quieter")}" data-g="{10 ** ((aim - t["lv"]) / 20):.4f}"><h2>{esc(name)}</h2><small>{esc(t["key"] if n in twice else n)}{f", {w['takes']}: {len(fs)}" if len(fs) > 1 else ""}</small>']
        if b.get("want"):
            h.append(f'<p class="want">{esc(b["want"])}</p>')
        h.append('<div class="row">')
        if m.get("stems"):
            sid, on = [ref(os.path.join(folder, s["file"])) for s in m["stems"]], [s.get("on", [0, 0]) for s in m["stems"]]
            h.append(f"<button data-ids='{json.dumps(sid)}' data-on='{json.dumps(on)}'>{esc(w['play'])}</button><label>{esc(w['level'])}<input type=range data-x min=0 max=100 value=100></label>")
        else:
            h += [f"<button data-ids='{json.dumps([k])}'>{esc(w['play']) if len(ids) == 1 else i + 1}</button>" for i, k in enumerate(ids)]
            if len(ids) > 1:
                h.append(f"<button data-ids='{json.dumps(ids)}'>{esc(w['all'])}</button>")
        if m.get("loop") and not m.get("stems"):
            h.append(f"<button data-loop class=on>{esc(w['loop'])}</button>")
        if w["quieter"]:
            h.append(f"<label class=q>{esc(w['quieter'])}<input type=range data-q min=-24 max=0 step=1 value=0><output></output></label>")
        h.append('</div><div class="row">' + "".join(f"<button data-v>{esc(w[k])}</button>" for k in ("good", "fix", "no")) + "</div>" + (f'<div class="row"><small>{esc(w["best"])}</small>' + "".join(f'<button data-t aria-pressed=false aria-label="{esc(w["best"])} {i + 1}">{i + 1}</button>' for i in range(len(ids))) + "</div>" if len(ids) > 1 else "") + f'<textarea rows=1 aria-label="{esc(w["note"])}" placeholder="{esc(w["note"])}"></textarea></section>')
        body.append("".join(h))
    doc = f"""<!DOCTYPE html><html lang="{w['lang']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head>
<body><main><h1>{esc(title)}</h1><p>{esc(w['how'])}</p>{''.join(body)}</main><footer><label><input type=checkbox id=even checked>{esc(w['even'])}</label><button id=stop>{esc(w['stop'])}</button><button id=rest{"" if w["rest"] else " hidden"}>{esc(w['rest'])}</button><button id=copy data-done="{esc(w['copied'])}">{esc(w['copy'])}</button></footer>
<script type="application/json" id="d">{json.dumps(data)}</script><script>{JS}</script></body></html>"""
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    return {"ok": True, "page": os.path.abspath(out), "sounds": len(items), "mb": round(len(doc) / 1e6, 1), "note": "more than 12 sounds tire the ear: split the round" if len(items) > 12 else "", **({"brief_without_sound": lost} if lost else {})}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="Sounds")
    ap.add_argument("--brief", default="")
    ap.add_argument("--strings", default="")
    A.cli(page, ap)
