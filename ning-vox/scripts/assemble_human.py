#!/usr/bin/env python3
"""真人录音（路径 B）：按语气段录好的音频 → 去首尾静音 → 按停顿拼接 → manifest。

用法：
    python3 scripts/assemble_human.py --dir 02-旁白/原始录音 --out-dir 02-旁白 \
        --script 01-口播/口播稿-老王式.txt --total 60

--dir 里的文件必须按 01、02… 编号（01.mp3 / 01.m4a / 01.wav / 01 第一段.m4a 均可），编号对应口播稿的语气段。
校验（缺了会直接报错退出，不写出看似成功的成品）：
  - 未编号文件、重复编号 → 报错；
  - 传了 --script：录音段号必须和稿子逐段一一对应（缺段 / 多段 / 乱号都报错）；
  - 某段录音几乎无声（峰值 < 0.005，或裁后有效内容 < 0.15s）→ 报错并列出生问题的段号；
  - 片尾静音超过 --max-tail（默认 2.0s）或内容太长放不下 → 报错。
脚本参数与 laowang_tts.py 一致：片头 0.20 / 普通 0.28 / 结构 0.55（结构转折段读稿子头 # struct-after）。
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
    ap.add_argument("--max-tail", type=float, default=2.0, help="片尾静音上限（秒）；超过视为漏段或 --total 过大，直接报错")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    src_dir = Path(args.dir)
    if not src_dir.is_dir():
        raise SystemExit(f"录音目录不存在：{src_dir}")
    files, unnamed = [], []
    for p in sorted(src_dir.iterdir()):
        if p.suffix.lower() not in AUDIO_EXT or not p.is_file():
            continue
        m = re.match(r"^(\d{2})(?:[\s._\-]|$)", p.stem)
        if m:
            files.append((m.group(1), p))
        else:
            unnamed.append(p.name)
    if not files and not unnamed:
        raise SystemExit(f"{src_dir} 里没有音频文件（mp3/m4a/wav…）")
    if unnamed:
        raise SystemExit(
            "录音文件需要按段编号（01.mp3、02.mp3…），这些文件没有编号：\n  " + "、".join(unnamed[:10])
            + ("…" if len(unnamed) > 10 else "") + "\n请重命名为 01、02… 对应口播稿的语气段后再跑。")
    rec = {}
    dups = []
    for cid, p in files:
        if cid in rec:
            dups.append(cid)
            continue
        rec[cid] = p
    if dups:
        raise SystemExit(f"录音编号重复：{', '.join(sorted(set(dups)))}（每个段号只能有一个音频文件）。")

    texts, meta = {}, {}
    if args.script:
        sp = Path(args.script)
        if not sp.exists():
            raise SystemExit(f"口播稿不存在：{sp}")
        segs = dt.parse_script(sp)
        texts = {s["id"]: s["text"] for s in segs}
        meta = dt.script_meta(sp)
        script_ids = [s["id"] for s in segs]
        missing = [i for i in script_ids if i not in rec]
        extra = sorted(i for i in rec if i not in texts)
        if missing or extra:
            msg = "录音段号与口播稿对不上："
            if missing:
                msg += f"\n  - 缺段：{', '.join(missing)}"
            if extra:
                msg += f"\n  - 多出稿子没有的段号：{', '.join(extra)}"
            raise SystemExit(msg + "\n请按 01..NN 与稿子逐段对应补齐/重命名后再跑。未写出 preview-旁白.wav。")
        resolved = [(i, rec[i]) for i in script_ids]
    else:
        ids = sorted(rec)
        expect = [f"{i:02d}" for i in range(1, len(ids) + 1)]
        if ids != expect:
            raise SystemExit(
                f"录音编号不连续：现有 {', '.join(ids)}，应为 {', '.join(expect)}。\n"
                f"请补齐缺的段，或传 --script 01-口播/口播稿-老王式.txt 让脚本按稿子核对。未写出 preview-旁白.wav。")
        resolved = [(i, rec[i]) for i in ids]
    struct_after_raw = args.struct_after if args.struct_after is not None else meta.get("struct-after", "02,08")
    STRUCT_AFTER = {x.strip() for x in struct_after_raw.split(",") if x.strip()}
    print(f"录音：{src_dir}（{len(resolved)} 段）")
    if args.dry_run:
        for cid, p in resolved:
            print(f"  {cid} {p.name}")
        return

    clips, entries, problems = [], [], []
    for cid, p in resolved:
        raw = decode(p)
        peak = float(np.abs(raw).max()) if len(raw) else 0.0
        if peak < 0.005:
            problems.append(f"{cid} 几乎没有声音（峰值 {peak:.4f}，{p.name}）")
            continue
        x = trim(raw)
        f = int(0.005 * SR)
        if len(x) > 2 * f:
            x = x.copy()
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        dur = len(x) / SR
        if dur < 0.15:
            problems.append(f"{cid} 有效内容太短（{dur:.2f}s，{p.name}）")
            continue
        clips.append(x)
        entries.append(dict(id=cid, text=texts.get(cid, ""), duration=round(dur, 2), bad=[]))
        print(f"{cid} {dur:.2f}s  {p.name}")
    if problems:
        raise SystemExit(
            "这些录音有问题，请只补录/更换它们后再跑（其余段不用动）：\n  - " + "\n  - ".join(problems)
            + "\n未写出 preview-旁白.wav。")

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

    gaps_total = LEAD + gap * n_norm + STRUCT_GAP * n_struct
    if tail > args.max_tail:
        raise SystemExit(
            f"片尾静音会达 {tail:.2f}s（录音合计 {clip_sum:.2f}s，目标 {TOTAL:g}s，片尾上限 {args.max_tail:g}s）：\n"
            f"  多半是漏了段，或 --total 偏大。检查 01..NN 是否齐全，或把 --total 调小。未写出 preview-旁白.wav。")
    if tail < 0.2:
        raise SystemExit(
            f"录音太长：内容 {clip_sum:.2f}s + 停顿 {gaps_total:.2f}s = {clip_sum + gaps_total:.2f}s，"
            f"目标只有 {TOTAL:g}s（片尾只剩 {tail:.2f}s）。\n"
            f"  回口播稿删字，或把 --total 调大。未写出 preview-旁白.wav。")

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