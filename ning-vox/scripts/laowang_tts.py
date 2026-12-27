#!/usr/bin/env python3
"""老王式口播：按语气段整段合成 + 选 take + 拼接 + 生成 manifest（路径 A）。

用法：
    python3 scripts/laowang_tts.py --script 01-口播/口播稿-老王式.txt --out-dir 02-旁白 --total 60
    python3 scripts/laowang_tts.py --script ... --out-dir ... --only 03     # 只重跑第 3 段，其余复用
    python3 scripts/laowang_tts.py --script ... --out-dir ... --force      # 全稿重跑（改了声线/参数时用）
    python3 scripts/laowang_tts.py --script ... --dry-run                   # 只检查解析与停顿参数

输入口播稿 txt：每行一个语气段「编号 台词」；# 开头是注释。
  头部可写 `# struct-after: 02,08` 指定结构转折段（其后停顿 --struct-gap）；不写则用参数或默认。
产出（--out-dir 下）：01..NN.mp3、*.alignment.json、*.meta.json（台词+参数的缓存指纹）、preview-旁白.wav、manifest.json
缓存：每段旁边有 .meta.json，记录台词、音色、模型、参数；重跑时台词和参数没变的段直接复用，
      改过的段、失败没生成的段自动补跑（中断后重跑会接着做，不会全部重合成）。--force 强制全部重跑。
停顿：片头 --lead 0.20s，普通段间 --gap 0.28s，结构转折 --struct-gap 0.55s，片尾补足（0.35–1.8s）。
      片尾静音仍超过 --max-tail（默认 2.0s）或内容超长放不下 → 直接报错退出，不写出一份看似成功的坏成品。
某段无标点处静音 > 0.22s（如 "AI" 被劈成 A…I）判废重合成，最多 --takes 次。
剪裁：按音频真实包络（RMS > -45dB）找说话起止，首尾各留 0.04/0.06s 余量再淡入淡出；
      alignment 的字级时间只用于停顿诊断，绝不用于裁切（它的 endTime 常比实际尾音早，会切掉最后一个字）。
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


def speech_bounds(x, sr=SR, thresh_db=-45.0, frame=0.02, hop=0.01, pad_head=0.04, pad_tail=0.06):
    """按音频包络（RMS）找真实说话起止，供裁剪切点使用。

    不能用 ASR 对齐的字级时间戳裁切：对齐的 endTime 只到字头/主元音附近，常比实际尾音早
    0.1–0.3 秒；按它 +0.03s 切会把最后一个字的收音剪掉（听感是“刚出声就切走”）。
    """
    if len(x) == 0:
        return 0, 0
    fr, hp = int(frame * sr), int(hop * sr)
    if len(x) < fr:
        return 0, len(x)
    csum = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    starts = np.arange(0, len(x) - fr + 1, hp)
    rms = np.sqrt((csum[starts + fr] - csum[starts]) / fr + 1e-12)
    idx = np.where(20 * np.log10(rms) > thresh_db)[0]
    if len(idx) == 0:
        return 0, len(x)
    start = idx[0] * hp / sr
    end = (idx[-1] * hp + fr) / sr
    a = max(0, int((start - pad_head) * sr))
    b = min(len(x), int((end + pad_tail) * sr))
    return a, b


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
    ap.add_argument("--only", default=None, help="只重合成这一段（其余复用已有且与当前稿子匹配的 mp3 / alignment）")
    ap.add_argument("--force", action="store_true", help="忽略缓存，全部重新合成（改了声线/参数时用）")
    ap.add_argument("--max-tail", type=float, default=2.0, help="片尾静音上限（秒）；超过视为漏段或 --total 过大，直接报错")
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
    if args.only and args.only not in {c[0] for c in chunks_src}:
        raise SystemExit(f"--only {args.only} 不在口播稿段号里：{', '.join(c[0] for c in chunks_src)}")

    out_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = dict(text="", voice=dt.VOICE, model=dt.MODEL, settings=dt.DEFAULT_VOICE_SETTINGS)

    def meta_path(cid):
        return out_dir / f"{cid}.meta.json"

    def cached(cid):
        """已有 mp3/alignment/meta 且台词、音色、参数与当前一致 → 返回 alignment；否则 None。"""
        mp3, al_path = out_dir / f"{cid}.mp3", out_dir / f"{cid}.alignment.json"
        if not (mp3.exists() and mp3.stat().st_size > 0 and al_path.exists() and meta_path(cid).exists()):
            return None
        try:
            m = json.loads(meta_path(cid).read_text(encoding="utf-8"))
            if any(m.get(k) != v for k, v in fingerprint.items() if k != "text"):
                return None
            if m.get("text") != fingerprint["text"]:
                return None
            return json.loads(al_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    entries = []
    for cid, text in chunks_src:
        fingerprint["text"] = text
        mp3 = out_dir / f"{cid}.mp3"
        al_path = out_dir / f"{cid}.alignment.json"
        if args.only and cid != args.only:
            al = cached(cid)
            if al is None:
                raise SystemExit(
                    f"--only {args.only} 时其余段必须与当前稿子/参数一致，但 {cid} 缺失或已过期。\n"
                    f"去掉 --only 整稿重跑即可：会复用没变的段，只补过期的段。")
            w = flat(al)
            dur = (w[-1]["endTime"] - w[0]["startTime"]) if w else 0.0
            entries.append(dict(id=cid, text=text, duration=round(dur, 2), bad=check(al, text)))
            print(f"{cid} 复用 {dur:.2f}s（--only {args.only}）")
            continue
        if not args.force and not (args.only and cid == args.only):
            al = cached(cid)
            if al is not None:
                w = flat(al)
                dur = (w[-1]["endTime"] - w[0]["startTime"]) if w else 0.0
                bad = check(al, text)
                entries.append(dict(id=cid, text=text, duration=round(dur, 2), bad=bad))
                print(f"{cid} 复用 {dur:.2f}s（台词与参数未变）", flush=True)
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
            raise SystemExit(f"{cid} 合成失败（{args.takes} 次都没拿到音频）；检查 Key / 网络后重试，"
                             f"已成功的段已缓存，重跑只会补失败和过期的段；也可换路径 B/C")
        _, _, au, al, bad, dur = best
        mp3.write_bytes(au)
        al_path.write_text(json.dumps(al, ensure_ascii=False, indent=1), encoding="utf-8")
        meta_path(cid).write_text(json.dumps(dict(id=cid, **fingerprint), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{cid} {dur:.2f}s 异常{bad}  {text[:22]}…", flush=True)
        entries.append(dict(id=cid, text=text, duration=round(dur, 2), bad=bad))

    # 解码 + 裁剪 + 拼接
    # 裁切按真实包络（speech_bounds），不用 alignment 的字尾时间：alignment 只用于 check() 的停顿诊断。
    clips = []
    for e in entries:
        x = decode(out_dir / f"{e['id']}.mp3")
        a, b = speech_bounds(x)
        c = x[a:b].copy()
        fin, fout = min(int(0.008 * SR), len(c)), min(int(0.025 * SR), len(c))
        if fin:
            c[:fin] *= np.linspace(0, 1, fin)
        if fout:
            c[-fout:] *= np.linspace(1, 0, fout)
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

    gaps_total = LEAD + gap * n_norm + STRUCT_GAP * n_struct
    if tail > args.max_tail:
        raise SystemExit(
            f"片尾静音会达 {tail:.2f}s（旁白合计 {clip_sum:.2f}s，目标 {TOTAL:g}s，片尾上限 {args.max_tail:g}s）：\n"
            f"  多半是稿子段数少了，或 --total 偏大。检查口播稿是否齐全，或把 --total 调小。未写出 preview-旁白.wav。")
    if tail < 0.2:
        raise SystemExit(
            f"旁白太长：内容 {clip_sum:.2f}s + 停顿 {gaps_total:.2f}s = {clip_sum + gaps_total:.2f}s，"
            f"目标只有 {TOTAL:g}s（片尾只剩 {tail:.2f}s）。\n"
            f"  回口播稿删字（不改 speed），或把 --total 调大。未写出 preview-旁白.wav。")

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