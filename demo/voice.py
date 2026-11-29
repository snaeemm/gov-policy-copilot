"""Cloned-voice narration with a speaker-similarity check.

Each sentence is generated with several seeds by F5-TTS (zero-shot clone from a
12 s reference of the author's voice); the take closest to the reference voice
(Resemblyzer cosine similarity) is kept. Sentences are joined into one WAV per block.

  uv run --no-project --python 3.11 --with f5-tts --with "torch==2.8.*" \
    --with "torchaudio==2.8.*" --with resemblyzer --with "setuptools<81" \
    python demo/voice.py blocks.json out_dir
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from f5_tts.api import F5TTS
from resemblyzer import VoiceEncoder, preprocess_wav

REF = Path(__file__).parent / "work" / "ref12.wav"
REF_TEXT = (
    "Well, this is essentially me trying to make an AI actually replicate my voice, right? "
    "Just to see if I can get along things in a really nice fashion."
)
SEEDS = [7, 21, 42, 99]
MIN_SIM = 0.80
GAP_S = 0.22


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.?!])\s+", text) if s.strip()]


def main() -> None:
    blocks = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    tts = F5TTS(model="F5TTS_v1_Base", device="cpu")
    enc = VoiceEncoder("cpu", verbose=False)
    ref_emb = enc.embed_utterance(preprocess_wav(str(REF)))
    report = []
    for b in blocks:
        target = out / f"{b['id']}.wav"
        if target.exists():
            continue
        parts, sr = [], 24000
        for sent in sentences(b["text"]):
            best = None
            for seed in SEEDS:
                wav, sr, _ = tts.infer(str(REF), REF_TEXT, sent, seed=seed, nfe_step=32, speed=1.0)
                sim = float(ref_emb @ enc.embed_utterance(preprocess_wav(wav, source_sr=sr)))
                if best is None or sim > best[0]:
                    best = (sim, wav, seed)
                if sim >= MIN_SIM + 0.05:
                    break
            assert best is not None
            report.append(
                {
                    "block": b["id"],
                    "sentence": sent,
                    "similarity": round(best[0], 3),
                    "seed": best[2],
                }
            )
            print(f"{b['id']} sim={best[0]:.3f} seed={best[2]} | {sent[:70]}", flush=True)
            parts += [best[1], np.zeros(int(GAP_S * sr), dtype=np.float32)]
        sf.write(target, np.concatenate(parts), sr)
    (out / "similarity.json").write_text(json.dumps(report, indent=1))
    print("VOICEDONE")


if __name__ == "__main__":
    main()
