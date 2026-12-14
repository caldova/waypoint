"""Ch2-1 v2 narrated cut: the kit recording toronto-ch2-1-v2\\recordings\\2026-12-14-014303.mp4 as the
picture, cut to the narration takes in narration-ch2-1-v2 (Ava, AI voice). Each take gets a list of picture
ops over the recording: ("play", a, b, speed) or ("hold", t, seconds). A take's picture is never shorter than
its words + PAD (the last frame holds), so the picture never runs ahead of the voice.
Run from demo1\\: python build-ch2-1-v2-narrated.py  ->  narrated-v2\\ch2-1-narrated-v2.mp4 / .srt / -takes.txt"""
import array, json, os, re, shutil, subprocess, wave

FF = shutil.which("ffmpeg") or r"C:\Users\sejuare\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe"
FP = shutil.which("ffprobe") or FF.replace("ffmpeg.exe", "ffprobe.exe")
HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.join(HERE, "packs", "toronto-ch2-1-v2", "recordings", "2026-12-14-014303.mp4")
NARR = os.path.join(HERE, "narration-ch2-1-v2")
SEG = os.path.join(HERE, "segments-ch2-1-v2")
OUTDIR = os.path.join(HERE, "narrated-v2")
OUT = os.path.join(OUTDIR, "ch2-1-narrated-v2")
PAD = 1.35     # picture after each line before the next line starts
LEAD = 0.4
CARD = 3.5
ENC = ["-an", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "30"]

# Recording times (s) from scene detection + frame checks of 2026-12-14-014303.mp4.
PLAN = [
    ("ask",          [("play", 3.0, 10.0, 1.15)]),                           # home, prompt typed, sent
    ("workiq",       [("play", 10.0, 15.8, 1)]),                          # Work IQ result: email, zip, xlsx
    ("run-session",  [("play", 15.8, 23.2, 1)]),                          # child session unzips + serves
    ("efe-numbers",  [("play", 23.2, 33.5, 1)]),                          # Efe's app: $3.40 / $3.85 / $54,000
    ("upgrade-ask",  [("hold", 33.5, 3.0), ("play", 33.5, 40.5, 1)]),     # canvas, then the request typed
    ("issues",       [("play", 40.5, 48.0, 1), ("hold", 48.0, 8.0), ("play", 48.0, 51.6, 1)]),  # 6 issues, 6 sessions
    ("finished",     [("hold", 51.6, 1.0), ("play", 51.6, 55.0, 1)]),     # swap to Waypoint at 52.2
    ("done-merged",  [("play", 55.0, 59.8, 1)]),                          # Done, PR #7 merged, daily 7:00
    ("automations",  [("play", 59.9, 63.6, 1)]),                          # Automations page
    ("waypoint",     [("play", 63.6, 73.8, 1.6)]),                        # "Run Waypoint in demo mode", canvas
    ("queue",        [("play", 73.8, 77.25, 0.5)]),                       # queue + INV-ANN-2610 rate check
    ("run-ask",      [("play", 77.3, 89.6, 2.5)]),                        # typed request, Run assurance dialog
    ("activity",     [("play", 89.7, 108.4, 1.75)]),                      # queued, running, $18,000 at risk
    ("case",         [("play", 108.45, 112.7, 1)]),                       # Recover $18,000.00, 93%, 5 clauses
    ("where",        [("play", 113.9, 126.4, 1)]),                        # "Show me where...", case citations
    ("amendment",    [("play", 126.4, 133.0, 1)]),                        # Amendment 2 §2 highlighted
    ("handoff",      [("play", 133.0, 137.4, 1)]),
]


def ff(args):
    subprocess.run([FF, "-nostdin", "-y", "-loglevel", "error"] + args, check=True,
                   stdin=subprocess.DEVNULL, timeout=900)


def dur(p):
    return float(subprocess.run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True, timeout=60).stdout or 0)


def op_clip(op, out):
    if op[0] == "play":
        _, a, b, sp = op
        ff(["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", REC, "-vf", f"setpts=(PTS-STARTPTS)/{sp},fps=30",
            *ENC, out])
    else:
        _, t, d = op
        ff(["-ss", f"{t:.3f}", "-i", REC, "-frames:v", "1", out + ".png"])
        ff(["-loop", "1", "-framerate", "30", "-t", f"{d:.3f}", "-i", out + ".png", *ENC, out])
        os.remove(out + ".png")


def concat(parts, out, extra=None):
    lst = out + ".txt"
    with open(lst, "w") as f:
        f.writelines(f"file '{os.path.basename(p)}'\n" for p in parts)
    ff(["-f", "concat", "-safe", "0", "-i", lst] + (extra or ["-c", "copy"]) + [out])


status = subprocess.run(["python", "tools/narrate.py", "status"], cwd=NARR, capture_output=True, text=True,
                        timeout=120).stdout
takes = [(float(a), float(b)) for a, b in re.findall(r"take\s+([\d.]+)-\s*([\d.]+) s", status)]
assert len(takes) == len(PLAN), (len(takes), len(PLAN))

shutil.rmtree(SEG, ignore_errors=True)
os.makedirs(SEG)
os.makedirs(OUTDIR, exist_ok=True)
files, starts, gaps, t = [], [], [], 0.0
lead = os.path.join(SEG, "000-lead.mp4")
op_clip(("hold", 3.0, LEAD), lead)
files.append(lead)
t += dur(lead)
for i, ((s, e), (label, ops)) in enumerate(zip(takes, PLAN)):
    parts = []
    for j, op in enumerate(ops):
        p = os.path.join(SEG, f"{i + 1:02}-{j}.mp4")
        op_clip(op, p)
        parts.append(p)
    raw = os.path.join(SEG, f"{i + 1:02}-raw.mp4")
    concat(parts, raw)
    need = (e - s) + PAD
    have = dur(raw)
    out = os.path.join(SEG, f"{i + 1:02}-{label}.mp4")
    if have < need:
        ff(["-i", raw, "-vf", f"tpad=stop_mode=clone:stop_duration={need - have + 0.1:.3f}", "-t", f"{need:.3f}",
            *ENC, out])
    else:
        os.replace(raw, out)
    starts.append(t)
    d = dur(out)
    gaps.append(d - (e - s))
    files.append(out)
    t += d
card = os.path.join(SEG, "99-card.mp4")
ff(["-f", "lavfi", "-i", f"color=c=0x0b1020:s=1920x1080:r=30:d={CARD}", "-vf",
    "drawtext=fontfile='C\\:/Windows/Fonts/segoeui.ttf':text='Narration\\: AI-generated voice':fontcolor=white:"
    "fontsize=40:x=(w-tw)/2:y=(h-th)/2", *ENC, card])
vid_end = t
files.append(card)
t += dur(card)
TOTAL = t
vo = os.path.join(SEG, "video-only.mp4")
concat(files, vo)

with wave.open(os.path.join(NARR, "assets", "video", "narration.wav")) as w:
    rate = w.getframerate()
    assert w.getnchannels() == 1 and w.getsampwidth() == 2
    src = array.array("h", w.readframes(w.getnframes()))
buf = array.array("h", bytes(2 * int(TOTAL * rate + rate)))
for (s, e), o in zip(takes, starts):
    seg = src[int(s * rate):int(e * rate)]
    buf[int(o * rate):int(o * rate) + len(seg)] = seg
wav = os.path.join(SEG, "narration-track.wav")
with wave.open(wav, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes(buf[:int(TOTAL * rate)].tobytes())
m4a = os.path.join(SEG, "narration-track.m4a")
ff(["-i", wav, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000", "-c:a", "aac_mf", "-b:a", "192k", m4a])
ff(["-i", vo, "-i", m4a, "-map", "0:v", "-map", "1:a", "-c", "copy", "-t", f"{TOTAL:.3f}",
    "-movflags", "+faststart", OUT + ".mp4"])

words = [(w, float(s), float(e)) for w, s, e in re.findall(
    r"\[\s*['\"](.*?)['\"]\s*,\s*([\d.]+)\s*,\s*([\d.]+)",
    open(os.path.join(NARR, "film", "words.mjs"), encoding="utf-8").read())]


def out_time(x):
    for (s, e), o in zip(takes, starts):
        if s - 0.05 <= x <= e + 0.05:
            return o + (x - s)


cues, cur = [], []
for w, s, e in words:
    o1 = out_time(s)
    if o1 is None:
        continue
    o2 = out_time(e) or o1 + (e - s)
    w = w.replace("\\'", "'").replace('\\"', '"')
    if cur and (o1 - cur[-1][2] > 0.6 or len(cur) >= 9):
        cues.append(cur); cur = []
    cur.append((w, o1, o2))
    if w.endswith((".", "?", "!")):
        cues.append(cur); cur = []
if cur:
    cues.append(cur)
cues.append([("Narration: AI-generated voice", vid_end, TOTAL)])
ts = lambda x: f"{int(x // 3600):02}:{int(x % 3600 // 60):02}:{int(x % 60):02},{int(round(x % 1 * 1000)) % 1000:03}"
with open(OUT + ".srt", "w", encoding="utf-8") as f:
    for i, c in enumerate(cues, 1):
        f.write(f"{i}\n{ts(c[0][1])} --> {ts(c[-1][2])}\n{' '.join(w for w, _, _ in c)}\n\n")
with open(OUT + "-takes.txt", "w") as f:
    f.writelines(f"{int(o // 60)}:{o % 60:05.2f}  take {i + 1:2}  {PLAN[i][0]:12} voice {e - s:4.1f}s  after {g:4.1f}s\n"
                 for i, ((s, e), o, g) in enumerate(zip(takes, starts, gaps)))
print(f"total {TOTAL:.2f}s; max silence after a line {max(gaps):.2f}s")
