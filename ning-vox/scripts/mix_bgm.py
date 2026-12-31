#!/usr/bin/env python3
"""旁白 + BGM 混音：BGM 低音量铺底 + 人声时自动压低（ducking）+ 首尾淡入淡出。

用法：
    python3 scripts/mix_bgm.py 02-旁白/旁白定稿.wav 04-配乐/bgm.m4a 02-旁白/带BGM.wav
    python3 scripts/mix_bgm.py 旁白.wav bgm.m4a 输出.wav 18 3.5     # BGM 比人声低 18 dB、duck 3.5 dB
    python3 scripts/mix_bgm.py 旁白.wav bgm.m4a 输出.wav 20 4       # 更安静的风格（折纸等）
    python3 scripts/mix_bgm.py 旁白.wav bgm.m4a 输出.wav --sfx-from 03-画面/timeline.json   # 加画面音效 cue

默认：BGM 比人声活动 RMS 低 18 dB，有人声时再压 3.5 dB，片头淡入 0.6s、片尾淡出 1.2s。
音效（可选）：timeline.json 顶层 "sfx": [{"t": 1.2, "kind": "paper_slap", "gain_db": 0}, ...]
kind 支持 paper_slap（纸拍）/ tick（木鱼滴答）/ whoosh（滑动）/ rip（撕纸）/ stamp（盖章）/ pop；
确定性合成（同参数同结果），跟画面 cue 共用同一张时间表。
输出固定 24kHz 单声道 wav；BGM 不够长会循环铺满。只依赖 numpy。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import json

import numpy as np

SR = 24000
FADE_IN, FADE_OUT = 0.6, 1.2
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


def load(path: str) -> np.ndarray:
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"找不到音频：{p}")
    tmp = None
    if p.suffix.lower() != ".wav":
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
        ff = find_ffmpeg()
        if shutil.which("afconvert"):
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "1", str(p), tmp],
                           check=True, capture_output=True)
        elif ff:
            subprocess.run([ff, "-y", "-v", "error", "-i", str(p), "-ar", str(SR), "-ac", "1",
                            "-acodec", "pcm_s16le", tmp], check=True)
        else:
            raise SystemExit("需要 afconvert（macOS）或 ffmpeg 来解码非 wav 音频")
        p = Path(tmp)
    try:
        with wave.open(str(p)) as w:
            if w.getframerate() != SR or w.getnchannels() != 1:
                # 非 24k 单声道 wav：用 ffmpeg 重采样
                ff = find_ffmpeg()
                if not ff:
                    raise SystemExit(f"需要 {SR}Hz 单声道 wav：{path}")
                tmp2 = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
                subprocess.run([ff, "-y", "-v", "error", "-i", str(p), "-ar", str(SR), "-ac", "1",
                                "-acodec", "pcm_s16le", tmp2], check=True)
                if tmp:
                    os.unlink(tmp)
                tmp = tmp2
                with wave.open(tmp) as w2:
                    return np.frombuffer(w2.readframes(w2.getnframes()), dtype=np.int16).astype(np.float32) / 32768
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def smooth(x: np.ndarray, win_s: float) -> np.ndarray:
    n = max(1, int(SR * win_s))
    k = np.hanning(n)
    k /= k.sum()
    return np.convolve(x, k, mode="same")


def synth_sfx(kind: str, seed: int = 0) -> np.ndarray:
    """确定性合成一个短音效（24k 单声道 float32，峰值归一化）。"""
    rng = np.random.default_rng(seed)
    sr = SR
    if kind == "paper_slap":
        n = int(0.16 * sr); t = np.arange(n) / sr
        noise = rng.standard_normal(n) * np.exp(-t * 38)
        body = np.sin(2 * np.pi * (95 - 40 * t / 0.16) * t) * np.exp(-t * 24) * 0.9
        x = noise * 0.9 + body
    elif kind == "tick":
        n = int(0.05 * sr); t = np.arange(n) / sr
        x = np.sin(2 * np.pi * 1150 * t) * np.exp(-t * 90) + 0.3 * rng.standard_normal(n) * np.exp(-t * 160)
    elif kind == "whoosh":
        n = int(0.30 * sr); t = np.arange(n) / sr
        env = np.sin(np.pi * t / 0.30) ** 2
        x = rng.standard_normal(n) * env
        k = np.hanning(9); k /= k.sum(); x = np.convolve(x, k, mode="same")
    elif kind == "rip":
        n = int(0.24 * sr); t = np.arange(n) / sr
        mod = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * (28 + 22 * t / 0.24) * t))
        x = rng.standard_normal(n) * np.exp(-t * 9) * mod
        k = np.hanning(5); k /= k.sum(); x = np.convolve(x, k, mode="same")
    elif kind == "stamp":
        n = int(0.12 * sr); t = np.arange(n) / sr
        x = np.sin(2 * np.pi * 140 * t) * np.exp(-t * 45) + 0.6 * rng.standard_normal(n) * np.exp(-t * 70)
    elif kind == "pop":
        n = int(0.10 * sr); t = np.arange(n) / sr
        f = 180 + 520 * np.exp(-t * 55)
        x = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 30)
    else:
        raise SystemExit(f"未知音效 kind：{kind}（支持 paper_slap / tick / whoosh / rip / stamp / pop）")
    x = x - x.mean()
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def main(argv=None):
    ap = argparse.ArgumentParser(description="旁白 + BGM 混音（低音量铺底 + ducking + 淡入淡出）")
    ap.add_argument("voice", help="人声 wav（如 02-旁白/旁白定稿.wav）")
    ap.add_argument("bgm", help="BGM 文件（m4a / mp3 / wav）")
    ap.add_argument("out", help="输出 wav")
    ap.add_argument("below_db", nargs="?", type=float, default=18.0, help="BGM 比人声活动 RMS 低多少 dB（默认 18）")
    ap.add_argument("duck_db", nargs="?", type=float, default=3.5, help="有人声时再压低多少 dB（默认 3.5）")
    ap.add_argument("--sfx-from", metavar="TIMELINE_JSON", default=None,
                    help="从 timeline.json 的 sfx 列表读画面音效 cue 并合成混入")
    args = ap.parse_args(argv)

    v = load(args.voice)
    b = load(args.bgm)
    if len(b) == 0:
        raise SystemExit(f"BGM 是空文件：{args.bgm}")
    if len(b) < len(v):
        b = np.tile(b, int(np.ceil(len(v) / len(b))))
    b = b[:len(v)].copy()

    hop = int(SR * 0.02)
    env = np.sqrt(np.convolve(v ** 2, np.ones(hop) / hop, mode="same") + 1e-12)
    active = env > (env.max() * 10 ** (-30 / 20))
    voice_rms = np.sqrt(np.mean(v[active] ** 2)) if active.any() else np.sqrt(np.mean(v ** 2) + 1e-12)

    b = b - b.mean()
    bgm_rms = np.sqrt(np.mean(b ** 2)) + 1e-12
    target = voice_rms * 10 ** (-args.below_db / 20)
    b = b * (target / bgm_rms)

    gate = smooth(active.astype(np.float32), 0.12)
    b = b * (10 ** (-(args.duck_db * gate) / 20))

    fi, fo = int(FADE_IN * SR), int(FADE_OUT * SR)
    if fi < len(b):
        b[:fi] *= np.linspace(0, 1, fi) ** 2
    if fo < len(b):
        b[-fo:] *= np.linspace(1, 0, fo) ** 2

    mix = v + b

    if args.sfx_from:
        tl = json.loads(Path(args.sfx_from).read_text(encoding="utf-8"))
        cues = tl.get("sfx") or []
        sfx_bus = np.zeros(len(v), dtype=np.float32)
        base = voice_rms * 0.55
        for i, c in enumerate(cues):
            t = float(c.get("t", -1))
            if t < 0:
                continue
            x = synth_sfx(c.get("kind", "paper_slap"), seed=int(c.get("seed", i)))
            g = base * 10 ** (float(c.get("gain_db", 0)) / 20.0)
            a = int(t * SR)
            if a >= len(sfx_bus):
                continue
            seg = x[: max(0, len(sfx_bus) - a)]
            sfx_bus[a:a + len(seg)] += seg * g
        mix = mix + sfx_bus
        print(f"音效 cue {len(cues)} 条（来自 {args.sfx_from}）")

    peak = float(np.abs(mix).max())
    if peak > 0.98:
        mix *= 0.98 / peak
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())

    def db(x):
        return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
    print(f"人声活动 RMS {db(v[active]):.1f} dBFS | BGM RMS {db(b):.1f} dBFS | 差 {db(v[active]) - db(b):.1f} dB")
    print(f"mix peak {20 * np.log10(max(peak, 1e-9)):.1f} dBFS | 输出 {out}（{len(mix) / SR:.2f}s）")


if __name__ == "__main__":
    main()