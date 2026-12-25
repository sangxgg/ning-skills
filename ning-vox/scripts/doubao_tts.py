#!/usr/bin/env python3
"""豆包语音合成 3.0 基础库 + 逐句合成小工具（渊博小叔 3.0）。

被 laowang_tts.py 与 check_env.py import；也可以单独用：
    python3 scripts/doubao_tts.py --script 01-口播/口播稿-老王式.txt --out-dir 02-旁白-逐句
    python3 scripts/doubao_tts.py --text "只合成一句看看" --out /tmp/test.mp3

Key 查找顺序：环境变量 DOUBAO_VOICE_API_KEY → 当前目录 .env → ~/.config/doubao-voice/api_key
口播稿 txt：每行「编号 台词」或只有台词；空行与 # 注释忽略。
"""
import argparse
import base64
import json
import os
import re
import sys
import urllib.request
import uuid
from pathlib import Path

VOICE = "multi_male_yuanboxiaoshu_v3_uranus_bigtts"
MODEL = "doubao-seed-tts-3.0"
URL = f"https://voice.cn-beijing.volces.com/api/v3/text-to-speech/{VOICE}/streaming"

# 固定参数（不要随意改；理由见 references/narration.md）
DEFAULT_VOICE_SETTINGS = {
    "speed": 0.95,
    "volume": 1.0,
    "pitch": 0,
    "instructions": ["自然口语，像跟同事面对面讲解，不要播音腔"],
}


def load_key() -> str:
    k = os.environ.get("DOUBAO_VOICE_API_KEY")
    if k and k.strip():
        return k.strip()
    envf = Path.cwd() / ".env"
    if envf.exists():
        for line in envf.read_text(errors="ignore").splitlines():
            if line.startswith("DOUBAO_VOICE_API_KEY="):
                v = line.split("=", 1)[1].strip().strip("'\"")
                if v:
                    return v
    kf = Path.home() / ".config/doubao-voice/api_key"
    if kf.exists() and kf.read_text().strip():
        return kf.read_text().strip()
    raise SystemExit(
        "找不到豆包语音 API Key：请设环境变量 DOUBAO_VOICE_API_KEY、在项目 .env 写入，"
        "或保存到 ~/.config/doubao-voice/api_key（步骤见 references/setup.md）；"
        "没有账号可改走真人录音或无声字幕版")


def parse_script(path) -> list[dict]:
    """读口播稿 txt：每行「编号 台词」或只有台词；空行、# 注释忽略。"""
    out, n = [], 0
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\d{2})[\s.、:：]+(.*)$", line)
        if m:
            cid, text = m.group(1), m.group(2).strip()
        else:
            n += 1
            cid, text = f"{n:02d}", line
        if text:
            out.append({"id": cid, "text": text})
    if not out:
        raise SystemExit(f"口播稿为空或格式不对：{path}")
    return out


def script_meta(path) -> dict:
    """读口播稿头部注释里的元信息，如 `# struct-after: 02,08`。"""
    meta = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        if not raw.strip().startswith("#"):
            continue
        body = raw.strip().lstrip("#").strip()
        m = re.match(r"^([a-z\-]+)\s*[:：]\s*(.+)$", body)
        if m:
            meta[m.group(1).strip()] = m.group(2).strip()
    return meta


def synthesize(text: str, settings: dict | None = None, pronunciation: list[str] | None = None):
    """合成一段话。返回 (mp3 bytes, alignment 列表, 错误字符串或 None)。"""
    key = load_key()
    body = {
        "text": text,
        "model_id": MODEL,
        "enable_subtitle": True,
        "output_format": {"format": "mp3", "sample_rate": 24000, "bit_rate": 64000},
        "voice_settings": {**DEFAULT_VOICE_SETTINGS, **(settings or {})},
    }
    if pronunciation:
        body["pronunciation_dictionary"] = {"tone": pronunciation}
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"X-Api-Key": key, "Content-Type": "application/json", "X-Request-Id": str(uuid.uuid4())},
    )
    audio = bytearray()
    aligns, err = [], None
    with urllib.request.urlopen(req, timeout=240) as resp:
        for raw in resp:
            line = raw.decode("utf-8").strip()
            if not line:
                continue
            ev = json.loads(line)
            t = ev.get("event")
            if t == "audio":
                audio += base64.b64decode(ev["audio"])
            elif t == "alignment":
                aligns.append({"text": ev.get("text"), "words": ev.get("words")})
            elif t == "error":
                err = json.dumps(ev, ensure_ascii=False)
    return bytes(audio), aligns, err


def main(argv=None):
    ap = argparse.ArgumentParser(description="豆包语音合成 3.0：逐句合成（诊断 / 原稿版）")
    ap.add_argument("--script", default=None, help="口播稿 txt")
    ap.add_argument("--out-dir", default=None, help="输出目录（逐句合成 mp3 + alignment + manifest.json）")
    ap.add_argument("--text", default=None, help="只合成一句话")
    ap.add_argument("--out", default=None, help="配合 --text：输出 mp3 路径")
    args = ap.parse_args(argv)

    if args.text:
        audio, aligns, err = synthesize(args.text)
        if err or not audio:
            raise SystemExit(f"合成失败：{err}")
        out = Path(args.out or "test.mp3")
        out.write_bytes(audio)
        print(f"已写入 {out}（{len(audio)} 字节）")
        return

    if not args.script:
        raise SystemExit("需要 --script 或 --text")
    script = Path(args.script)
    out_dir = Path(args.out_dir or "02-旁白-逐句")
    out_dir.mkdir(parents=True, exist_ok=True)
    sentences = parse_script(script)
    manifest, cursor = [], 0.0
    for s in sentences:
        audio, aligns, err = synthesize(s["text"])
        if err or not audio:
            raise SystemExit(f"[{s['id']}] 合成失败：{err}")
        mp3 = out_dir / f"{s['id']}.mp3"
        mp3.write_bytes(audio)
        (out_dir / f"{s['id']}.alignment.json").write_text(json.dumps(aligns, ensure_ascii=False, indent=1), encoding="utf-8")
        words = [w for a in aligns for w in a.get("words", [])]
        dur = (words[-1]["endTime"] - words[0]["startTime"]) if words else 0.0
        manifest.append({"id": s["id"], "text": s["text"], "duration": round(dur, 3),
                         "start": round(cursor, 3), "end": round(cursor + dur, 3)})
        print(f"[{s['id']}] {dur:.2f}s  {s['text'][:22]}…", flush=True)
        cursor += dur
    (out_dir / "manifest.json").write_text(json.dumps(
        {"voice": VOICE, "settings": DEFAULT_VOICE_SETTINGS, "total_duration": round(cursor, 3), "sentences": manifest},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"总时长 {cursor:.2f}s → {out_dir}")


if __name__ == "__main__":
    main()