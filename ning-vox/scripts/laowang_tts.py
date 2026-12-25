#!/usr/bin/env python3
"""老王式口播：按语气段整段合成 + 选 take + 拼接 + 生成 manifest（路径 A）。

用法：
    python3 scripts/laowang_tts.py --script 01-口播/口播稿-老王式.txt --out-dir 02-旁白 --total 60
    python3 scripts/laowang_tts.py --script ... --out-dir ... --only 03     # 只重跑第 3 段，其余复用
    python3 scripts/laowang_tts.py --script ... --dry-run                   # 只检查解析与停顿参数

输入口播稿 txt：每行一个语气段「编号 台词」；# 开头是注释。
  头部可写 `# struct-after: 02,08` 指定结构转折段（其后停顿 --struct-gap）；不写则用参数或默认。
产出（--out-dir 下）：01..NN.mp3、*.alignment.json、preview-旁白.wav、manifest.json
停顿：片头 --lead 0.20s，普通段间 --gap 0.28s，结构转折 --struct-gap 0.55s，片尾补足（1–1.8s）。
某段无标点处静音 > 0.22s（如 "AI" 被劈成 A…I）判废重合成，最多 --takes 次。
依赖：同目录 doubao_tts.py、numpy；音频解码优先 afconvert（macOS），否则 ffmpeg。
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
PUNCT = re.compile(r"^[，。、；：！？,.;:!?\s]$")
PUNCH = set("，。、；：！？,.;:!?")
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


def flat(a):
    return [x for seg in a for x in seg.get("words", [])]


def check(aligns, text):
    """无标点处词间静音 > 0.22s 记为异常。"""
    w = [x for x in flat(aligns) if not PUNCT.match(x["word"])]
    bad = []
    if not w:
        return ["无对齐数据"]
    pos = 0
    idx = []
    for q in w:
        i = text.find(q["word"], pos)
        if i < 0:
            i = pos
        idx.append((i, i + len(q["word"])))
        pos = i + len(q["word"])
    for k in range(len(w) - 1):
        g = w[k + 1]["startTime"] - w[k]["endTime"]
        if g <= 0.22:
            continue
        if not any(ch in PUNCH for ch in text[idx[k][1]:idx[k + 1][0]]):
            bad.append(f"{w[k]['word']}→{w[k + 1]['word']} {g:.2f}s")
    return bad


def decode(path):
    """mp3/m4a/wav → 24k 单声道 float32。优先 afconvert（macOS），否则 ffmpeg。"""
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
            raise SystemExit("需要 afconvert（macOS）或 ffmpeg 来解码音频")
        with wave.open(tmp) as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main(argv=None):
    ap = argparse.ArgumentParser(description="老王式口播：按语气段合成 + 拼接 + manifest")
    ap.add_argument("--script", default="01-口播/口播稿-老王式.txt", help="口播稿 txt（每行：编号 台词）")
    ap.add_argument("--out-dir", default="02-旁白", help="输出目录")
    ap.add_argument("--total", type=float, default=60.0, help="目标总时长（秒）")
    ap.add_argument("--lead", type=float, default=0.20, help="片头留白")
    ap.add_argument("--gap", type=float, default=0.28, help="普通段间停顿")
    ap.add_argument("--struct-gap", type=float, default=0.55, help="结构转折处停顿")
    ap.add_argument("--struct-after", default=None, help="结构转折段 id，逗号分隔（默认读稿子头 # struct-after，否则 02,08）")
    ap.add_argument("--only", default=None, help="只重合成这一段（其余复用已有 mp3 / alignment）")
    ap.add_argument("--takes", type=int, default=4, help="每段最多合成几次选优")
    ap.add_argument("--dry-run", action="store_true", help="只解析与打印，不调用 TTS")
    args = ap.parse_args(argv)

    script = Path(args.script)
    if not script.exists():
        raise SystemExit(f"找不到口播稿：{script}")
    out_dir = Path(args.out_dir)
    chunks_src = [(s["id"], s["text"]) for s in dt.parse_script(script)]
    meta = dt.script_meta(script)
    struct_after_raw = args.struct_after if args.struct_after is not None else meta.get("struct-after", "02,08")
    STRUCT_AFTER = {x.strip() for x in struct_after_raw.split(",") if x.strip()}

    print(f"口播稿：{script}（{len(chunks_src)} 段）\n输出：{out_dir}")
    if args.dry_run:
        for cid, text in chunks_src:
            print(f"  {cid} {text}")
        print(f"目标 {args.total}s | 片头 {args.lead}s | 普通 {args.gap}s | 结构 {args.struct_gap}s（{sorted(STRUCT_AFTER)} 后）")
        return
    if len(chunks_src) < 2:
        raise SystemExit("至少需要 2 段口播稿")

    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for cid, text in chunks_src:
        mp3 = out_dir / f"{cid}.mp3"
        al_path = out_dir / f"{cid}.alignment.json"
        if args.only and cid != args.only:
            if not (mp3.exists() and al_path.exists()):
                raise SystemExit(f"--only {args.only} 时其余段必须已存在：缺 {cid}.mp3 / {cid}.alignment.json")
            al = json.loads(al_path.read_text())
            w = flat(al)
            dur = (w[-1]["endTime"] - w[0]["startTime"]) if w else 0.0
            entries.append(dict(id=cid, text=text, duration=round(dur, 2), bad=[]))
            print(f"{cid} 复用 {dur:.2f}s")
            continue
        best = None
        for attempt in range(1, args.takes + 1):
            try:
                au, al, er = dt.synthesize(text, dt.DEFAULT_VOICE_SETTINGS)
            except Exception as e:  # noqa: BLE001
                print(f"{cid} 第 {attempt} 次失败：{e}")
                au, al, er = None, None, str(e)
            if er or not au:
                print(f"{cid} 第 {attempt} 次失败：{er}")
                continue
            bad = check(al, text)
            w = flat(al)
            dur = (w[-1]["endTime"] - w[0]["startTime"]) if w else 0.0
            cand = (len(bad), abs(dur - len(text) / 5.4), au, al, bad, dur)
            if best is None or cand[:2] < best[:2]:
                best = cand
            if not bad:
                break
        if best is None:
            raise SystemExit(f"{cid} 合成失败（{args.takes} 次都没拿到音频）；检查 Key / 网络后重试，或换路径 B/C")
        _, _, au, al, bad, dur = best
        mp3.write_bytes(au)
        al_path.write_text(json.dumps(al, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{cid} {dur:.2f}s 异常{bad}  {text[:22]}…", flush=True)
        entries.append(dict(id=cid, text=text, duration=round(dur, 2), bad=bad))

    # 解码 + 裁剪 + 拼接
    clips = []
    for e in entries:
        x = decode(out_dir / f"{e['id']}.mp3")
        w = flat(json.loads((out_dir / f"{e['id']}.alignment.json").read_text()))
        if w:
            a = max(0, int((w[0]["startTime"] - 0.03) * SR))
            b = min(len(x), int((w[-1]["endTime"] + 0.03) * SR))
        else:
            a, b = 0, len(x)
        c = x[a:b].copy()
        f = int(0.005 * SR)
        c[:f] *= np.linspace(0, 1, f)
        c[-f:] *= np.linspace(1, 0, f)
        clips.append(c)

    TOTAL, LEAD, GAP, STRUCT_GAP = args.total, args.lead, args.gap, args.struct_gap
    clip_sum = sum(len(c) for c in clips) / SR
    n_struct = sum(1 for e in entries[:-1] if e["id"] in STRUCT_AFTER)
    n_norm = sum(1 for e in entries[:-1] if e["id"] not in STRUCT_AFTER)
    if n_norm == 0:
        n_norm = 1
    tail = TOTAL - clip_sum - LEAD - GAP * n_norm - STRUCT_GAP * n_struct
    if tail > 1.8:
        extra = (tail - 1.8) / n_norm
        gap = GAP + min(extra, 0.15)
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
        out.append(dict(id=e["id"], text=e["text"], start=round(start, 3), end=round(t, 3), bad=e["bad"]))
        if i < len(entries) - 1:
            g = STRUCT_GAP if e["id"] in STRUCT_AFTER else gap
            chunks.append(np.zeros(int(g * SR), dtype=np.float32))
            t += g
    chunks.append(np.zeros(max(0, int(tail * SR)), dtype=np.float32))
    t += max(0.0, tail)
    y = np.concatenate(chunks)
    with wave.open(str(out_dir / "preview-旁白.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
    man = dict(style="老王式：短句 + 我们 + 自问自答 + 口语路标 + 按语气段合成",
               total=round(t, 3),
               gaps=dict(lead=LEAD, normal=round(gap, 3), struct=STRUCT_GAP, tail=round(tail, 3)),
               sentences=out)
    (out_dir / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"total {t:.2f}s  clip_sum {clip_sum:.2f}s  gap {gap:.2f}s  tail {tail:.2f}s")
    print(f"→ {out_dir}/preview-旁白.wav，{out_dir}/manifest.json")


if __name__ == "__main__":
    main()