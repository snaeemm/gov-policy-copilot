"""Lay cloned-voice blocks over an existing screen recording at their anchor times.

A block starts at max(anchor, end of previous block + 0.3 s); if the narration runs
past the video, the last frame is held. Then the segment is appended to the main demo.

  python demo/remux.py <segment.mp4> <blocks.json> <voice_dir> <main.mp4> <out.mp4>
"""

import json
import subprocess
import sys
import wave
from pathlib import Path

FF = str(Path(__file__).parent / "work" / "ffmpeg")


def dur(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def probe(p: str) -> float:
    out = subprocess.run([FF, "-i", p], capture_output=True, text=True).stderr
    h, m, s = out.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def main() -> None:
    seg, blocks_p, vdir, main_mp4, out = sys.argv[1:6]
    blocks = json.loads(Path(blocks_p).read_text())
    t, inputs, filt, labels = 0.0, [], [], []
    for i, b in enumerate(blocks):
        w = Path(vdir) / f"{b['id']}.wav"
        start = max(b["start"], t + 0.3 if i else b["start"])
        t = start + dur(w)
        inputs += ["-i", str(w)]
        ms = int(start * 1000)
        filt.append(f"[{i + 1}:a]aresample=48000,adelay={ms}|{ms}[a{i}]")
        labels.append(f"[a{i}]")
    vlen = probe(seg)
    total = max(vlen, t + 1.0)
    hold = max(0.0, total - vlen)
    filt.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,apad[aout]")
    filt.append(
        f"[0:v]fps=30,scale=1440:900,format=yuv420p,tpad=stop_mode=clone:stop_duration={hold:.2f}[vout]"
    )
    tmp = Path(out).with_name("segment_voiced.mp4")
    subprocess.run(
        [
            FF,
            "-y",
            "-loglevel",
            "error",
            "-i",
            seg,
            *inputs,
            "-filter_complex",
            ";".join(filt),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            f"{total:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-ac",
            "1",
            str(tmp),
        ],
        check=True,
    )
    subprocess.run(
        [
            FF,
            "-y",
            "-loglevel",
            "error",
            "-i",
            main_mp4,
            "-i",
            str(tmp),
            "-filter_complex",
            "[0:v]fps=30,scale=1440:900,setsar=1,format=yuv420p[v0];[1:v]setsar=1[v1];"
            "[0:a]aresample=48000,aformat=channel_layouts=mono[a0];[1:a]aformat=channel_layouts=mono[a1];"
            "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            out,
        ],
        check=True,
    )
    print(f"segment {vlen:.1f}s -> {total:.1f}s (held {hold:.1f}s); wrote {out}")


if __name__ == "__main__":
    main()
