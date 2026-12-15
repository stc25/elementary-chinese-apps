"""Generate the vocabulary audio of a unit with edge-tts (adapted from the General course's script).

    .venv/bin/python tools/build_audio.py 1          # unit 1: only files whose text or voice changed
    .venv/bin/python tools/build_audio.py 1 --force  # regenerate everything
    .venv/bin/python tools/build_audio.py all        # every unit that has a vocab.yaml

Makes, in content/units/unitNN/audio/:
  vocab/<word>.mp3       each vocabulary word
  vocab/<word>_ex.mp3    each vocabulary example sentence

Only vocabulary is synthesised. The listening texts and other recordings are recorded by real speakers
and placed in the same audio/ folder by hand; this script never touches them.

A file is regenerated only when its text or voice settings change: audio/vocab/manifest.json stores a
fingerprint of what was used for each file. Needs internet access (edge-tts) and ffmpeg (pydub).
"""

import asyncio
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import edge_tts
import yaml
from pydub import AudioSegment

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
# The same voice as the narrator who reads the vocabulary in the General course.
VOCAB_VOICE = {"voice": "zh-CN-XiaoxiaoNeural", "rate": "-10%", "pitch": "+0Hz"}


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


async def speak(text, settings, out_file):
    await edge_tts.Communicate(text, settings["voice"], rate=settings["rate"],
                               pitch=settings["pitch"]).save(str(out_file))


def fingerprint(parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def build_clip(text, settings, out_path):
    """Speak one text and save it as an MP3 (re-encoded by pydub, as in the General course)."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "clip.mp3"
        asyncio.run(speak(text, settings, f))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        AudioSegment.from_mp3(f).export(out_path, format="mp3")


def main(unit_no, force=False):
    unit_dir = CONTENT / "units" / f"unit{unit_no:02d}"
    vocab_file = unit_dir / "vocab.yaml"
    if not vocab_file.exists():  # the assessment unit has none
        print(f"unit {unit_no}: no vocab.yaml, nothing to do")
        return
    vocab_dir = unit_dir / "audio" / "vocab"
    manifest_path = vocab_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    jobs = []  # (file name in vocab/, text)
    for vset in load(vocab_file).get("sets", []):
        for w in vset["words"]:
            jobs.append((f"{w['word']}.mp3", w["word"]))
            jobs.append((f"{w['word']}_ex.mp3", w["example"]["zh"]))

    made = skipped = 0
    for name, text in jobs:
        fp = fingerprint([text, VOCAB_VOICE])
        out = vocab_dir / name
        if not force and out.exists() and manifest.get(name) == fp:
            skipped += 1
            continue
        print("making", name)
        build_clip(text, VOCAB_VOICE, out)
        manifest[name] = fp
        made += 1
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True))

    # Drop audio for words that no longer exist (only files this script made).
    wanted = {name for name, _ in jobs}
    for name in sorted(set(manifest) - wanted):
        (vocab_dir / name).unlink(missing_ok=True)
        del manifest[name]
        print("removed", name)
    if vocab_dir.exists():
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"unit {unit_no}: {made} made, {skipped} unchanged")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    force = "--force" in sys.argv
    if args[0] == "all":
        units = sorted(int(p.name[4:]) for p in (CONTENT / "units").glob("unit[0-9][0-9]"))
    else:
        units = [int(args[0])]
    for n in units:
        main(n, force=force)
