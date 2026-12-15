"""Generate a unit's audio with edge-tts, using the fixed voices in content/cast.yaml.

    .venv/bin/python tools/build_audio.py 1          # unit 1: only files whose text or voices changed
    .venv/bin/python tools/build_audio.py 1 --force  # regenerate everything

Makes, in content/units/unitNN/audio/:
  <text id>.mp3          the story episode and every listening text (one clip per line, joined with pauses)
  vocab/<word>.mp3       each vocabulary word
  vocab/<word>_ex.mp3    each vocabulary example sentence

Vocabulary files are regenerated when their text, voice or settings change: manifest.json stores a
fingerprint of what was used for each file. The episode and listening files are recordings by real
speakers: an existing one is never overwritten or deleted, not even with --force. TTS is made only for a
text that has no file yet (a stand-in until it is recorded); if a recorded text has changed since, the
script prints a reminder to re-record it. Needs internet access (edge-tts) and ffmpeg (pydub).
This uses the same libraries as the ZH_reader utility, plus per-character speed and pitch.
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
PAUSE_MS = {"dialogue": 500, "default": 650}
VOCAB_VOICE = "narrator"


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def voice_settings(cast, speaker):
    c = cast[speaker]
    return {"voice": c["voice"], "rate": f"{c.get('rate', 0):+d}%", "pitch": f"{c.get('pitch', 0):+d}Hz"}


def check_shared_voices(block, cast):
    """Stop if two characters who must not share a voice appear in the same recording."""
    speakers = {line.get("speaker", "narrator") for line in block["lines"]}
    for s in speakers:
        clash = speakers & set(cast[s].get("avoid_with", []))
        if clash:
            sys.exit(f"{block['id']}: {s} shares a voice with {', '.join(clash)} (see cast.yaml)")


async def speak(text, settings, out_file):
    await edge_tts.Communicate(text, settings["voice"], rate=settings["rate"],
                               pitch=settings["pitch"]).save(str(out_file))


def fingerprint(parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def build_clips(items, out_path, pause_ms):
    """items: [(text, settings)]. Speak each, join with pauses, save as one MP3."""
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, (text, settings) in enumerate(items):
            f = Path(tmp) / f"{i:03d}.mp3"
            asyncio.run(speak(text, settings, f))
            files.append(f)
        combined = AudioSegment.empty()
        for i, f in enumerate(files):
            if i:
                combined += AudioSegment.silent(duration=pause_ms)
            combined += AudioSegment.from_mp3(f)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        combined.export(out_path, format="mp3")


def main(unit_no, force=False):
    unit_dir = CONTENT / "units" / f"unit{unit_no:02d}"
    audio_dir = unit_dir / "audio"
    cast = load(CONTENT / "cast.yaml")["characters"]
    manifest_path = audio_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    jobs = []  # (relative file name, [(text, settings)], pause_ms)
    recorded = set()  # episode and listening files: protected once they exist
    blocks = [load(unit_dir / "unit.yaml")["episode"]]
    blocks += load(unit_dir / "listening.yaml").get("texts", [])
    for block in blocks:
        if not block.get("audio"):
            continue
        check_shared_voices(block, cast)
        items = [(line["zh"], voice_settings(cast, line.get("speaker", "narrator")))
                 for line in block["lines"]]
        pause = PAUSE_MS["dialogue"] if block["kind"] == "dialogue" else PAUSE_MS["default"]
        jobs.append((block["audio"], items, pause))
        recorded.add(block["audio"])

    word_voice = voice_settings(cast, VOCAB_VOICE)
    vocab_file = unit_dir / "vocab.yaml"  # the assessment unit has none
    for vset in (load(vocab_file) if vocab_file.exists() else {}).get("sets", []):
        for w in vset["words"]:
            jobs.append((f"vocab/{w['word']}.mp3", [(w["word"], word_voice)], 0))
            jobs.append((f"vocab/{w['word']}_ex.mp3", [(w["example"]["zh"], word_voice)], 0))

    made = skipped = 0
    for name, items, pause in jobs:
        fp = fingerprint([items, pause])
        out = audio_dir / name
        if name in recorded and out.exists():
            if manifest.get(name) != fp:
                print(f"kept recording {name}: its text has changed, re-record it")
            skipped += 1
            continue
        if not force and out.exists() and manifest.get(name) == fp:
            skipped += 1
            continue
        print("making", name)
        build_clips(items, out, pause)
        manifest[name] = fp
        made += 1
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True))

    # Drop audio for texts and words that no longer exist.
    wanted = {name for name, _, _ in jobs}
    for name in sorted(set(manifest) - wanted):
        del manifest[name]
        if name.startswith("vocab/"):
            (audio_dir / name).unlink(missing_ok=True)
            print("removed", name)
        else:
            print(f"kept {name}: no longer used by the unit (a recording; delete it by hand)")
    if audio_dir.exists():
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"unit {unit_no}: {made} made, {skipped} unchanged")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    main(int(args[0]), force="--force" in sys.argv)
