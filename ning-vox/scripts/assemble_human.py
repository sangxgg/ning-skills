#!/usr/bin/env python3
"""真人录音（路径 B）：按语气段录好的音频 → 去首尾静音 → 按停顿拼接 → manifest。

用法：
    python3 scripts/assemble_human.py --dir 02-旁白/原始录音 --out-dir 02-旁白 \
        --script 01-口播/口播稿-老王式.txt --total 60

--dir 里的文件按文件名排序，编号 01、02… 对应口播稿的语气段（01.mp3 / 01.m4a / 01.wav 均可）。
不带编号的文件也会按文件名排序依次编号。脚本参数与 laowang_tts.py 一致：片头 0.20 / 普通 0.28 / 结构 0.55。
输出：preview-旁白.wav、manifest.json（每段 start/end；字幕时间轴用它）。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import doubao_tts as dt

SR = 24000
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".amr"}
FF_CANDIDATES = [
    "/usr/bin/ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg",
    "/Users/lee/Library/Application Support/bilibili/ffmpeg/ffmpeg",
    str(Path.home() / ".config/ning-vox/ffmpeg"),
]


def find_ffmpeg():
    for c in (os.environ.get("NING_VOX_FFMPEG"), os.environ.get("FFMPEG"), shutil.which("ffmpeg"), *FF_CANDIDATES):
        if c and Path(c).exists():
            return str(c)
    return None


def decode(path):
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    try:
        ff = find_ffmpeg()
        if shutil.which("afconvert"):
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "1", str(path), tmp],
                           check=True, capture_output=True)
        elif ff:
            subprocess.run([ff, "-y", "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "1",
                            "-acodec", "pcm_s16le", tmp], check=True)
        else:
            raise SystemExit("需要 afconvert（macOS）或 ffmpeg 来解码录音")
        with wave.open(tmp) as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def trim(x, thresh_ratio=0.03, margin=0.06):
    if len(x) == 0:
        return x
    peak = float(np.abs(x).max()) or 1.0
    idx = np.where(np.abs(x) > peak * thresh_ratio)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(margin * SR))
    b = min(len(x), idx[-1] + int(margin * SR))
    return x[a:b]


def main(argv=None):
    ap = argparse.ArgumentParser(description="真人录音按语气段拼接 + manifest")
    ap.add_argument("--dir", required=True, help="录音目录（01.mp3、02.mp3…）")
    ap.add_argument("--out-dir", default="02-旁白", help="输出目录")
    ap.add_argument("--script", default=None, help="口播稿 txt（用于把台词写进 manifest；可选）")
    ap.add_argument("--total", type=float, default=60.0, help="目标总时长（秒）")
    ap.add_argument("--lead", type=float, default=0.20)
    ap.add_argument("--gap", type=float, default=0.28)
    ap.add_argument("--struct-gap", type=float, default=0.55)
    ap.add_argument("--struct-after", default=None, help="结构转折段 id，逗号分隔（默认读稿子头 # struct-after，否则 02,08）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    src_dir = Path(args.dir)
    if not src_dir.is_dir():
        raise SystemExit(f"录音目录不存在：{src_dir}")
    files = []
    for p in sorted(src_dir.iterdir()):
        if p.suffix.lower() not in AUDIO_EXT:
            continue
        m = re.match(r"^(\d{2})[\s._\-]+", p.name) or re.match(r"^(\d{2})\.", p.name)
        files.append((m.group(1) if m else None, p))
    files = [(cid, p) for cid, p in files if p.is_file()]
    if not files:
        raise SystemExit(f"{src_dir} 里没有音频文件（mp3/m4a/wav…）")
    # 编号补齐
    resolved = []
    for i, (cid, p) in enumerate(files, 1):
        resolved.append((cid or f"{i:02d}", p))

    texts = {}
    meta = {}
    if args.script and Path(args.script).exists():
        texts = {s["id"]: s["text"] for s in dt.parse_script(args.script)}
        meta = dt.script_meta(Path(args.script))
    struct_after_raw = args.struct_after if args.struct_after is not None else meta.get("struct-after", "02,08")
    STRUCT_AFTER = {x.strip() for x in struct_after_raw.split(",") if x.strip()}
    print(f"录音：{src_dir}（{len(resolved)} 段）")
    if args.dry_run:
        for cid, p in resolved:
            print(f"  {cid} {p.name}")
        return

    clips, entries = [], []
    for cid, p in resolved:
        x = trim(decode(p))
        f = int(0.005 * SR)
        if len(x) > 2 * f:
            x = x.copy()
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        clips.append(x)
        dur = len(x) / SR
        entries.append(dict(id=cid, text=texts.get(cid, ""), duration=round(dur, 2), bad=[]))
        print(f"{cid} {dur:.2f}s  {p.name}")

    TOTAL, LEAD, GAP, STRUCT_GAP = args.total, args.lead, args.gap, args.struct_gap
    clip_sum = sum(len(c) for c in clips) / SR
    n_struct = sum(1 for e in entries[:-1] if e["id"] in STRUCT_AFTER)
    n_norm = max(1, sum(1 for e in entries[:-1] if e["id"] not in STRUCT_AFTER))
    tail = TOTAL - clip_sum - LEAD - GAP * n_norm - STRUCT_GAP * n_struct
    if tail > 1.8:
        gap = GAP + min((tail - 1.8) / n_norm, 0.15)
        tail = TOTAL - clip_sum - LEAD - gap * n_norm - STRUCT_GAP * n_struct
    elif tail < 0.35:
        gap = max(0.18, GAP - (0.35 - tail) / n_norm)
        tail = TOTAL - clip_sum - LEAD - gap * n_norm - STRUCT_GAP * n_struct
    else:
        gap = GAP

    chunks = [np.zeros(int(LEAD * SR), dtype=np.float32)]
    t = LEAD
    out = []
    for i, e in enumerate(entries):
        start = t
        chunks.append(clips[i])
        t += len(clips[i]) / SR
        out.append(dict(id=e["id"], text=e["text"], start=round(start, 3), end=round(t, 3), bad=[]))
        if i < len(entries) - 1:
            g = STRUCT_GAP if e["id"] in STRUCT_AFTER else gap
            chunks.append(np.zeros(int(g * SR), dtype=np.float32))
            t += g
    chunks.append(np.zeros(max(0, int(tail * SR)), dtype=np.float32))
    t += max(0.0, tail)
    y = np.concatenate(chunks)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_dir / "preview-旁白.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
    man = dict(style="真人录音：按语气段拼接",
               total=round(t, 3),
               gaps=dict(lead=LEAD, normal=round(gap, 3), struct=STRUCT_GAP, tail=round(tail, 3)),
               sentences=out)
    (out_dir / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"total {t:.2f}s  clip_sum {clip_sum:.2f}s  gap {gap:.2f}s  tail {tail:.2f}s")
    print(f"→ {out_dir}/preview-旁白.wav，{out_dir}/manifest.json")


if __name__ == "__main__":
    main()