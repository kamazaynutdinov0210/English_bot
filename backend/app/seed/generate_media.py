"""Generate ORIGINAL media assets for seed content (no external downloads).

- Word pronunciation WAVs via Windows SAPI TTS (optional; falls back silently).
- Short original lesson videos: generated frames + TTS narration -> MP4 via the
  ffmpeg binary bundled with imageio-ffmpeg. All content is original.
- Original listening WAVs for placement listening items.

Safe to skip: app works without generated media (transcript fallback).
Cross-platform note: TTS uses Windows System.Speech; on non-Windows, word
audio/listening/video generation is skipped and assets remain unset.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
CONTENT = Path(__file__).resolve().parent / "content"

LISTENING = {
    "listening_a1.wav": "Hello. My name is Sam. It is three o'clock.",
    "listening_a2.wav": "Hi, I'd like to book a table for two at seven, please.",
    "listening_b1.wav": "I know I'm late. I'm really sorry. Can you please forgive me this time?",
}


def _sapi_wav(text: str, out: Path) -> bool:
    """Windows SAPI TTS -> wav. Returns False if unavailable."""
    if sys.platform != "win32":
        return False
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.SetOutputToWaveFile('{str(out).replace(chr(39), chr(39)*2)}');"
        "$s.Speak([Console]::In.ReadToEnd());$s.Dispose();"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], input=text.encode(), check=True, capture_output=True, timeout=60)
        return out.exists() and out.stat().st_size > 0
    except (subprocess.SubprocessError, OSError):
        return False


def _ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return shutil.which("ffmpeg")


def generate_word_audio() -> int:
    audio_dir = ASSETS / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    vocab = json.loads((CONTENT / "vocab.json").read_text(encoding="utf-8"))
    n = 0
    for v in vocab:
        key = " ".join(v["english"].strip().lower().split()).replace(" ", "_")
        out = audio_dir / f"word_{key}.wav"
        if out.exists():
            continue
        if _sapi_wav(v["english"], out):
            n += 1
    return n


def generate_listening() -> int:
    audio_dir = ASSETS / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for name, text in LISTENING.items():
        out = audio_dir / name
        if out.exists():
            continue
        if _sapi_wav(text, out):
            n += 1
    return n


def _make_frame(text_lines: list[str], path: Path, size=(1280, 720)) -> None:
    try:
        from PIL import Image, ImageDraw
    except Exception:  # noqa: BLE001
        return
    img = Image.new("RGB", size, (24, 28, 38))
    d = ImageDraw.Draw(img)
    y = 80
    for line in text_lines:
        d.text((80, y), line, fill=(235, 238, 245))
        y += 60
    img.save(path)


def generate_videos() -> int:
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        return 0
    video_dir = ASSETS / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    data = json.loads((CONTENT / "courses.json").read_text(encoding="utf-8"))
    n = 0
    for course in data["courses"]:
        for lesson in course["lessons"]:
            v = lesson.get("video", {})
            url = v.get("url", "")
            if v.get("provider") != "direct" or not url:
                continue
            name = url.rsplit("/", 1)[-1]
            out = video_dir / name
            if out.exists():
                continue
            narration = lesson.get("transcript", lesson["title"])
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                wav = tmp_path / "narration.wav"
                frame = tmp_path / "frame.png"
                have_audio = _sapi_wav(narration, wav)
                _make_frame([lesson["title"], "", narration[:160]], frame)
                if frame.exists():
                    inputs = ["-loop", "1", "-i", str(frame)]
                    if have_audio:
                        inputs += ["-i", str(wav)]
                    else:
                        inputs += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
                    duration = str(lesson.get("duration_seconds", 20))
                    cmd = [
                        ffmpeg, "-y", *inputs, "-t", duration, "-r", "10",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out),
                    ]
                    try:
                        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
                        if out.exists() and out.stat().st_size > 0:
                            n += 1
                    except (subprocess.SubprocessError, OSError):
                        pass
    return n


def generate_vocab_images() -> int:
    """Original SVG vocabulary illustrations.

    Two card styles, both drawn from scratch here (no third-party artwork):
      - PICTURE words: concrete, easily pictured -> big glyph + the word.
      - CONTEXT words: abstract -> big glyph + the example sentence, because a
        decorative picture would not help the learner grasp the meaning.

    Output: assets/images/word_<key>.svg (served under /seed-assets/images/).
    """
    img_dir = ASSETS / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    vocab = json.loads((CONTENT / "vocab.json").read_text(encoding="utf-8"))
    n = 0
    for v in vocab:
        key = " ".join(v["english"].strip().lower().split()).replace(" ", "_")
        out = img_dir / f"word_{key}.svg"
        if out.exists():
            continue
        svg = _vocab_svg(v, context=v["english"].lower() in CONTEXT_WORDS)
        out.write_text(svg, encoding="utf-8")
        n += 1
    return n


# Abstract or otherwise hard-to-picture words: show context instead of a bare picture.
CONTEXT_WORDS = {
    "name", "food", "conversation", "vocabulary", "grammar", "pronunciation",
    "opinion", "experience", "environment", "decision", "solution", "responsible",
    "challenge", "achieve", "evidence", "significant", "perspective", "approach",
}

_PALETTES = [
    ("#e8f1ff", "#c7dcff", "#1f3a5f"),
    ("#fff2e0", "#ffd9a8", "#5a3a12"),
    ("#e9fbee", "#b9eccb", "#1d4a33"),
    ("#fdeaf2", "#f9c2da", "#5f2240"),
    ("#f0ebff", "#d7c9ff", "#37236b"),
    ("#e6fbfa", "#b6eeeb", "#144a48"),
]


def _xml_escape(s: str) -> str:
    """Escape text for XML/HTML content (entities written as numeric refs)."""
    return (
        s.replace("&", "&#38;")
        .replace("<", "&#60;")
        .replace(">", "&#62;")
        .replace('"', "&#34;")
    )


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def _vocab_svg(item: dict, *, context: bool) -> str:
    # deterministic palette (Python str hash is salted per process)
    bg1, bg2, ink = _PALETTES[zlib.crc32(item["english"].encode("utf-8")) % len(_PALETTES)]
    emoji = item.get("emoji", "📘")
    word = item["english"]
    w, h = 480, 360

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="{_xml_escape(word)}">',
        f"  <defs><linearGradient id=\"g\" x1=\"0\" y1=\"0\" x2=\"1\" y2=\"1\">"
        f'<stop offset="0%" stop-color="{bg1}"/><stop offset="100%" stop-color="{bg2}"/>'
        f"</linearGradient></defs>",
        f'  <rect width="{w}" height="{h}" rx="28" fill="url(#g)"/>',
    ]

    if context:
        # abstract word: glyph on top, example sentence underneath
        parts.append(f'  <text x="{w / 2}" y="140" font-size="96" text-anchor="middle" '
                     f'font-family="Apple Color Emoji,Segoe UI Emoji,Noto Color Emoji,sans-serif">{emoji}</text>')
        lines = _wrap(item.get("example_en", word), 34)[:3]
        y = 212
        for line in lines:
            parts.append(f'  <text x="{w / 2}" y="{y}" font-size="23" text-anchor="middle" fill="{ink}" '
                         f'font-family="Segoe UI,Roboto,Helvetica,Arial,sans-serif">{_xml_escape(line)}</text>')
            y += 32
        parts.append(f'  <text x="{w / 2}" y="{h - 26}" font-size="26" font-weight="700" text-anchor="middle" '
                     f'fill="{ink}" font-family="Segoe UI,Roboto,Helvetica,Arial,sans-serif">{_xml_escape(word)}</text>')
    else:
        # concrete word: big glyph + the word itself
        parts.append(f'  <text x="{w / 2}" y="190" font-size="150" text-anchor="middle" '
                     f'font-family="Apple Color Emoji,Segoe UI Emoji,Noto Color Emoji,sans-serif">{emoji}</text>')
        parts.append(f'  <text x="{w / 2}" y="272" font-size="40" font-weight="700" text-anchor="middle" '
                     f'fill="{ink}" font-family="Segoe UI,Roboto,Helvetica,Arial,sans-serif">{_xml_escape(word)}</text>')
        definition = item.get("definition_en")
        if definition:
            parts.append(f'  <text x="{w / 2}" y="312" font-size="22" text-anchor="middle" fill="{ink}" '
                         f'opacity="0.75" font-family="Segoe UI,Roboto,Helvetica,Arial,sans-serif">'
                         f'{_xml_escape(definition)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    w = generate_word_audio()
    l = generate_listening()
    v = generate_videos()
    i = generate_vocab_images()
    print(f"word audio: {w}, listening: {l}, videos: {v}, vocab images: {i}")


if __name__ == "__main__":
    main()
