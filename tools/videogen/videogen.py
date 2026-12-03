#!/usr/bin/env python3
"""Render conversation.md scripts into narrated MP4 explainer videos.

Every pattern, scenario and comparison folder can hold a conversation.md: a
dialogue between two engineers, split into scenes. Each scene shows one visual
(a title card, a list of key points, or one of the Mermaid diagrams from the
README.md in the same folder) while the two voices talk it through, with
subtitles at the bottom of the frame.

Requirements (macOS): python3 with Pillow, ffmpeg, the built-in `say` command,
and @mermaid-js/mermaid-cli (mmdc) for diagrams.

Usage:
  videogen.py check [paths...]          validate scripts, render nothing
  videogen.py render [paths...] --out DIR [--mmdc PATH] [--puppeteer JSON]

Paths may be conversation.md files or directories to search. With no paths,
the whole repository is used.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

SPEAKERS = {
    # name: (macOS voice, accent colour, role shown in the intro card)
    "Maya": ("Samantha", (14, 116, 144), "senior engineer"),
    "Arjun": ("Rishi", (194, 65, 12), "backend engineer"),
}

W, H = 1280, 720
CAPTION_H = 170
HEADER_H = 92
BG = (250, 250, 247)
INK = (28, 30, 34)
MUTED = (110, 114, 122)
RULE = (222, 222, 216)

FONT_DIR = "/System/Library/Fonts/Supplemental"
FONT = os.path.join(FONT_DIR, "Arial.ttf")
FONT_BOLD = os.path.join(FONT_DIR, "Arial Bold.ttf")

MAX_POINT_CHARS = 80
MAX_POINTS = 5
MAX_LINE_WORDS = 90
SCRIPT_NAME = "conversation.md"

# Spoken forms for terms the macOS voices mispronounce. Applied to audio only;
# subtitles keep the written form.
PRONOUNCE = [
    (r"\bPostgreSQL\b", "Postgres"),
    (r"\bMySQL\b", "My S Q L"),
    (r"\bNoSQL\b", "no sequel"),
    (r"\bSQL\b", "sequel"),
    (r"\bSQLite\b", "sequel lite"),
    (r"\betcd\b", "et see dee"),
    (r"\bgRPC\b", "G R P C"),
    (r"\bGraphQL\b", "graph Q L"),
    (r"\bJSON\b", "jason"),
    (r"\bNGINX\b|\bnginx\b", "engine X"),
    (r"\bHAProxy\b", "H A proxy"),
    (r"\bpgvector\b", "P G vector"),
    (r"\bp(\d\d)\b", r"P \1"),
    (r"\bk8s\b", "Kubernetes"),
    (r"\bfsyncs?\b", "F sync"),
    (r"\bfsynced\b", "F synced"),
    (r"\btsquery\b", "T S query"),
    (r"\btsvector\b", "T S vector"),
    (r"\bvs\.?\b", "versus"),
    (r"\be\.g\.", "for example"),
    (r"\bi\.e\.", "that is"),
    (r"\betc\.", "et cetera"),
    (r"(\d+)\s?ms\b", r"\1 milliseconds"),
    (r"(\d+)\s?MB\b", r"\1 megabytes"),
    (r"(\d+)\s?GB\b", r"\1 gigabytes"),
    (r"(\d+)\s?KB\b", r"\1 kilobytes"),
    (r"\bTTL\b", "T T L"),
    (r"\bTTLs\b", "T T Ls"),
    (r"\bCRDTs?\b", "C R D T"),
    (r"\bAPI\b", "A P I"),
    (r"\bAPIs\b", "A P Is"),
    (r"\bLLMs?\b", "L L M"),
    (r"\bRAG\b", "rag"),
    (r"\bOTP\b", "O T P"),
    (r"\bOTPs\b", "O T Ps"),
    (r"\bS3\b", "S 3"),
    (r"\bSQS\b", "S Q S"),
    (r"\bSSE\b", "S S E"),
    (r"\bQPS\b", "Q P S"),
    (r"\bDLQ\b", "dead letter queue"),
    (r"\bUUIDs?\b", "U U I D"),
    (r"\bACID\b", "acid"),
    (r"\bCAP\b", "cap"),
    (r"\bOLTP\b", "O L T P"),
    (r"\bOLAP\b", "O L A P"),
    (r"`", ""),
    (r"\*", ""),
    (r"->|-->|→", " to "),
]


class ScriptError(Exception):
    pass


# --------------------------------------------------------------------------
# Parsing


def mermaid_blocks(readme):
    if not os.path.exists(readme):
        return []
    blocks, cur = [], None
    with open(readme, encoding="utf-8") as f:
        for line in f:
            if cur is None and line.strip().startswith("```mermaid"):
                cur = []
            elif cur is not None and line.strip().startswith("```"):
                blocks.append("".join(cur))
                cur = None
            elif cur is not None:
                cur.append(line)
    return blocks


LINE_RE = re.compile(r"^\*\*(\w+):\*\*\s+(.+)$")
SHOW_RE = re.compile(r"^<!--\s*show:\s*(title|points|diagram\s+(\d+))\s*-->$")


def parse(path):
    """Return {'title', 'scenes': [{'heading', 'show', 'diagram', 'points', 'lines'}]}."""
    with open(path, encoding="utf-8") as f:
        raw = f.read().splitlines()
    errs = []
    title = None
    scenes = []
    cur = None
    for n, line in enumerate(raw, 1):
        s = line.strip()
        if not s:
            continue
        if s.startswith("# ") and title is None:
            title = s[2:].strip()
            continue
        if s.startswith("## "):
            cur = {"heading": s[3:].strip(), "show": None, "diagram": None,
                   "points": [], "lines": [], "at": n}
            scenes.append(cur)
            continue
        if cur is None:
            continue  # intro text between the title and the first scene
        m = SHOW_RE.match(s)
        if m:
            if cur["show"]:
                errs.append(f"{n}: second show directive in scene")
            cur["show"] = "diagram" if m.group(2) else m.group(1)
            cur["diagram"] = int(m.group(2)) if m.group(2) else None
            continue
        if s.startswith("- "):
            if cur["lines"]:
                errs.append(f"{n}: points must come before the dialogue")
            cur["points"].append(s[2:].strip())
            continue
        m = LINE_RE.match(s)
        if m:
            who, text = m.group(1), m.group(2).strip()
            if who not in SPEAKERS:
                errs.append(f"{n}: unknown speaker {who!r}")
            cur["lines"].append((who, text))
            continue
        errs.append(f"{n}: unexpected line: {s[:60]}")

    if not title:
        errs.append("missing '# Title' line")
    if len(scenes) < 3:
        errs.append(f"only {len(scenes)} scenes (need at least 3)")
    diagrams = mermaid_blocks(os.path.join(os.path.dirname(path), "README.md"))
    for sc in scenes:
        where = f"{sc['at']}: scene {sc['heading']!r}"
        if not sc["show"]:
            errs.append(f"{where}: missing <!-- show: ... --> directive")
        if sc["show"] == "points":
            if not 2 <= len(sc["points"]) <= MAX_POINTS:
                errs.append(f"{where}: needs 2-{MAX_POINTS} points, has {len(sc['points'])}")
            for p in sc["points"]:
                if len(p) > MAX_POINT_CHARS:
                    errs.append(f"{where}: point over {MAX_POINT_CHARS} chars: {p[:40]}...")
        elif sc["points"]:
            errs.append(f"{where}: bullet points only allowed with 'show: points'")
        if sc["show"] == "diagram" and not 1 <= sc["diagram"] <= len(diagrams):
            errs.append(f"{where}: diagram {sc['diagram']} but README has {len(diagrams)}")
        if not sc["lines"]:
            errs.append(f"{where}: no dialogue")
        for who, text in sc["lines"]:
            if len(text.split()) > MAX_LINE_WORDS:
                errs.append(f"{where}: {who} line over {MAX_LINE_WORDS} words")
    speakers = {w for sc in scenes for w, _ in sc["lines"]}
    if speakers != set(SPEAKERS):
        errs.append(f"both speakers must talk, found {sorted(speakers)}")
    if errs:
        raise ScriptError("\n".join(errs))
    return {"title": title, "scenes": scenes, "diagrams": diagrams}


def find_scripts(paths):
    out = []
    for p in paths or [REPO]:
        p = os.path.abspath(p)
        if os.path.isfile(p):
            out.append(p)
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("tools", "build")]
            if SCRIPT_NAME in files:
                out.append(os.path.join(root, SCRIPT_NAME))
    return sorted(out)


def video_name(script):
    rel = os.path.relpath(os.path.dirname(script), REPO)
    return rel.replace(os.sep, "--") + ".mp4"


# --------------------------------------------------------------------------
# Drawing

_fonts = {}


def font(size, bold=False):
    from PIL import ImageFont
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    return _fonts[key]


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("`", "").replace("**", "").replace("*", "")


def wrap(draw, text, fnt, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=fnt) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def base_frame(title, heading):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((48, 22), plain(title), font=font(20), fill=MUTED)
    d.text((48, 46), plain(heading), font=font(32, True), fill=INK)
    d.line([(48, HEADER_H), (W - 48, HEADER_H)], fill=RULE, width=2)
    return img


def draw_visual(img, scene, doc, diagram_png):
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(img)
    top, bottom = HEADER_H + 16, H - CAPTION_H - 16
    if scene["show"] == "diagram":
        dia = Image.open(diagram_png).convert("RGB")
        maxw, maxh = W - 96, bottom - top
        scale = min(maxw / dia.width, maxh / dia.height, 1.6)
        dia = dia.resize((max(1, int(dia.width * scale)), max(1, int(dia.height * scale))),
                         Image.LANCZOS)
        img.paste(dia, ((W - dia.width) // 2, top + (maxh - dia.height) // 2))
    elif scene["show"] == "points":
        fnt = font(30)
        y = top + 12
        for p in scene["points"]:
            lines = wrap(d, plain(p), fnt, W - 200)
            d.ellipse([84, y + 11, 96, y + 23], fill=SPEAKERS["Maya"][1])
            for ln in lines:
                d.text((116, y), ln, font=fnt, fill=INK)
                y += 40
            y += 18
    else:  # title card
        fnt = font(52, True)
        lines = wrap(d, plain(doc["title"]), fnt, W - 200)
        y = top + 40
        for ln in lines:
            tw = d.textlength(ln, font=fnt)
            d.text(((W - tw) / 2, y), ln, font=fnt, fill=INK)
            y += 66
        y += 20
        for who, (_, colour, role) in SPEAKERS.items():
            label = f"{who}, {role}"
            tw = d.textlength(label, font=font(28))
            d.text(((W - tw) / 2, y), label, font=font(28), fill=colour)
            y += 42


def draw_caption(img, who, text):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    colour = SPEAKERS[who][1]
    y0 = H - CAPTION_H
    d.rectangle([0, y0, W, H], fill=(255, 255, 255))
    d.line([(0, y0), (W, y0)], fill=RULE, width=2)
    d.rectangle([0, y0, 10, H], fill=colour)
    d.text((48, y0 + 16), who, font=font(24, True), fill=colour)
    fnt = font(27)
    for i, ln in enumerate(wrap(d, plain(text), fnt, W - 96)[:3]):
        d.text((48, y0 + 52 + i * 36), ln, font=fnt, fill=INK)


def caption_chunks(text):
    """Split a line into pieces that fit three caption lines."""
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    fnt = font(27)
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, cur = [], ""
    for s in sentences:
        trial = f"{cur} {s}".strip()
        if len(wrap(d, plain(trial), fnt, W - 96)) <= 3:
            cur = trial
            continue
        if cur:
            chunks.append(cur)
        cur = s
        while len(wrap(d, plain(cur), fnt, W - 96)) > 3:  # very long sentence
            words = cur.split()
            lo = len(words) // 2
            chunks.append(" ".join(words[:lo]))
            cur = " ".join(words[lo:])
    if cur:
        chunks.append(cur)
    return chunks


# --------------------------------------------------------------------------
# Audio


def spoken(text):
    text = plain(text)
    for pat, rep in PRONOUNCE:
        text = re.sub(pat, rep, text)
    return text


def tts(text, voice, out_wav, tmp):
    aiff = out_wav[:-4] + ".aiff"
    subprocess.run(["say", "-v", voice, "-r", "178", "-o", aiff, spoken(text)], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", aiff, "-ar", "22050",
                    "-ac", "1", "-sample_fmt", "s16", out_wav], check=True)
    os.remove(aiff)


def wav_seconds(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


def append_wav(out, path, silence_after):
    with wave.open(path) as w:
        out.writeframes(w.readframes(w.getnframes()))
    out.writeframes(b"\x00\x00" * int(22050 * silence_after))


# --------------------------------------------------------------------------
# Rendering


def render_diagram(src, cache, mmdc, puppeteer):
    key = hashlib.sha1(src.encode()).hexdigest()[:16]
    png = os.path.join(cache, key + ".png")
    if os.path.exists(png):
        return png
    mmd = os.path.join(cache, key + ".mmd")
    if src.lstrip().startswith("quadrantChart"):
        # The default 500x500 chart is unreadable once fitted into a 16:9 frame.
        src = ('%%{init: {"quadrantChart": {"chartWidth": 900, "chartHeight": 520, '
               '"pointLabelFontSize": 16, "quadrantLabelFontSize": 18}}}%%\n') + src
    with open(mmd, "w", encoding="utf-8") as f:
        f.write(src)
    cmd = [mmdc, "-i", mmd, "-o", png, "-s", "2", "-w", "1400", "-b", "white", "-t", "default"]
    if puppeteer:
        cmd += ["-p", puppeteer]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    return png


def render(script, out_dir, mmdc, puppeteer, cache):
    doc = parse(script)
    out = os.path.join(out_dir, video_name(script))
    with tempfile.TemporaryDirectory() as tmp:
        frames = []  # (png, seconds)
        audio_path = os.path.join(tmp, "audio.wav")
        audio = wave.open(audio_path, "wb")
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(22050)
        n = 0
        for si, sc in enumerate(doc["scenes"]):
            dia = None
            if sc["show"] == "diagram":
                dia = render_diagram(doc["diagrams"][sc["diagram"] - 1], cache, mmdc, puppeteer)
            scene_img = base_frame(doc["title"], sc["heading"])
            draw_visual(scene_img, sc, doc, dia)
            for li, (who, text) in enumerate(sc["lines"]):
                chunks = caption_chunks(text)
                for ci, chunk in enumerate(chunks):
                    n += 1
                    wav_path = os.path.join(tmp, f"{n:04d}.wav")
                    tts(chunk, SPEAKERS[who][0], wav_path, tmp)
                    last_chunk = ci == len(chunks) - 1
                    last_line = li == len(sc["lines"]) - 1
                    pause = 0.9 if (last_chunk and last_line) else 0.45 if last_chunk else 0.15
                    secs = wav_seconds(wav_path) + pause
                    append_wav(audio, wav_path, pause)
                    img = scene_img.copy()
                    draw_caption(img, who, chunk)
                    png = os.path.join(tmp, f"{n:04d}.png")
                    img.save(png)
                    frames.append((png, secs))
        audio.close()
        listing = os.path.join(tmp, "frames.txt")
        with open(listing, "w") as f:
            for png, secs in frames:
                f.write(f"file '{png}'\nduration {secs:.3f}\n")
            f.write(f"file '{frames[-1][0]}'\n")
        os.makedirs(out_dir, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", listing, "-i", audio_path,
            "-vf", "fps=10,format=yuv420p", "-c:v", "libx264", "-preset", "slow",
            "-tune", "stillimage", "-crf", "30",
            "-c:a", "aac", "-b:a", "64k", "-ac", "1",
            "-shortest", "-movflags", "+faststart", out,
        ], check=True)
    return out


RELEASE_URL = "https://github.com/neerajsinghi/system-design-patterns-go/releases/download/videos/"
WATCH_PREFIX = "> **Watch:**"


def video_minutes(mp4):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", mp4], check=True, capture_output=True, text=True)
    return max(1, round(float(out.stdout.strip()) / 60))


def link(script, out_dir):
    """Insert or refresh the Watch line under the README title."""
    mp4 = os.path.join(out_dir, video_name(script))
    if not os.path.exists(mp4):
        raise ScriptError(f"no rendered video at {mp4}")
    line = (f"{WATCH_PREFIX} [Maya and Arjun talk it through]({RELEASE_URL}{video_name(script)}) "
            f"(video, {video_minutes(mp4)} min) · [read the conversation]({SCRIPT_NAME})")
    readme = os.path.join(os.path.dirname(script), "README.md")
    with open(readme, encoding="utf-8") as f:
        lines = f.read().split("\n")
    # Drop any earlier Watch line (and the blank line after it), then put the
    # new one just before the first section heading, below the intro text.
    for i, ln in enumerate(lines):
        if ln.startswith(WATCH_PREFIX):
            del lines[i:i + 2 if i + 1 < len(lines) and lines[i + 1] == "" else i + 1]
            break
    first = next(i for i, ln in enumerate(lines) if ln.startswith("## "))
    lines[first:first] = [line, ""]
    text = "\n".join(lines)
    with open(readme, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["check", "render", "link"])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--out", default=os.path.join(REPO, "build", "videos"))
    ap.add_argument("--mmdc", default=shutil.which("mmdc") or "mmdc")
    ap.add_argument("--puppeteer", help="puppeteer config JSON passed to mmdc -p")
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args()

    scripts = find_scripts(args.paths)
    if not scripts:
        sys.exit("no conversation.md files found")
    failed = 0
    cache = os.path.join(args.out, ".diagrams")
    os.makedirs(cache, exist_ok=True)
    for s in scripts:
        rel = os.path.relpath(s, REPO)
        try:
            if args.mode == "check":
                parse(s)
                continue
            if args.mode == "link":
                link(s, args.out)
                continue
            target = os.path.join(args.out, video_name(s))
            if args.skip_existing and os.path.exists(target):
                continue
            out = render(s, args.out, args.mmdc, args.puppeteer, cache)
            print(f"ok   {rel} -> {os.path.basename(out)}", flush=True)
        except ScriptError as e:
            failed += 1
            print(f"FAIL {rel}\n  " + str(e).replace("\n", "\n  "), flush=True)
        except subprocess.CalledProcessError as e:
            failed += 1
            print(f"FAIL {rel}: {e}", flush=True)
    print(f"{len(scripts) - failed}/{len(scripts)} ok")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
