#!/usr/bin/env python3
"""环境自检：Python / Pillow / numpy / ffmpeg / 中文字体 / 豆包语音 Key。

用法：
    python3 scripts/check_env.py            # 只检查，不发请求
    python3 scripts/check_env.py --tts-test # 额外真合成一句，验证 Key / 开通 / 音色授权

退出码 0 = 画面与音频处理能力就绪（TTS Key 缺失只提示，不判失败）；1 = 有阻断项。
"""
import argparse
import os
import platform
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

FF_CANDIDATES = [
    "/usr/bin/ffmpeg",
    "/opt/homebrew/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
    "/Users/lee/Library/Application Support/bilibili/ffmpeg/ffmpeg",
    str(Path.home() / ".config/ning-vox/ffmpeg"),
]
FONT_CANDIDATES = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "Noto Sans CJK Bold"),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "Noto Sans CJK Regular"),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", "Noto Sans CJK Regular"),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", "Hiragino Sans GB"),
    ("/System/Library/Fonts/PingFang.ttc", "PingFang"),
    ("/System/Library/Fonts/Supplemental/Songti.ttc", "Songti"),
    ("C:/Windows/Fonts/msyhbd.ttc", "Microsoft YaHei Bold"),
    ("C:/Windows/Fonts/msyh.ttc", "Microsoft YaHei"),
    ("C:/Windows/Fonts/simhei.ttf", "SIMHEI"),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", "WenQuanYi Micro Hei"),
]


def find_ffmpeg():
    for c in (os.environ.get("NING_VOX_FFMPEG"), os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if c and Path(c).exists():
            return c
    for c in FF_CANDIDATES:
        if Path(c).exists():
            return c
    return None


def find_font():
    if os.environ.get("NING_VOX_FONT") and Path(os.environ["NING_VOX_FONT"]).exists():
        return os.environ["NING_VOX_FONT"], "NING_VOX_FONT"
    for c, name in FONT_CANDIDATES:
        if Path(c).exists():
            return c, name
    return None, None


def find_key():
    if os.environ.get("DOUBAO_VOICE_API_KEY"):
        return "环境变量 DOUBAO_VOICE_API_KEY"
    envf = Path.cwd() / ".env"
    if envf.exists() and "DOUBAO_VOICE_API_KEY=" in envf.read_text(errors="ignore"):
        return f"{envf}"
    kf = Path.home() / ".config/doubao-voice/api_key"
    if kf.exists() and kf.read_text(errors="ignore").strip():
        return str(kf)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="ning-vox 环境自检")
    ap.add_argument("--tts-test", action="store_true", help="真合成一句验证豆包语音 Key")
    args = ap.parse_args(argv)

    ok = True
    print(f"OS: {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python: {sys.version.split()[0]}  {sys.executable}")

    try:
        import PIL
        from PIL import Image, ImageDraw, ImageFont  # noqa: F401
        print(f"Pillow: {PIL.__version__}  OK")
    except Exception as e:  # noqa: BLE001
        print(f"Pillow: 缺失（{e}）→ pip install pillow")
        ok = False

    try:
        import numpy
        print(f"numpy: {numpy.__version__}  OK")
    except Exception as e:  # noqa: BLE001
        print(f"numpy: 缺失（{e}）→ pip install numpy")
        ok = False

    ff = find_ffmpeg()
    if ff:
        import subprocess
        ver = subprocess.run([ff, "-version"], capture_output=True, text=True).stdout.splitlines()
        enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        has_x264 = "libx264" in enc
        has_aac = " aac" in enc
        print(f"ffmpeg: {ff}  {' / '.join(ver[0].split()[2:3]) if ver else ''}")
        print(f"  编码器: libx264={'OK' if has_x264 else '缺失'}  aac={'OK' if has_aac else '缺失'}")
        if not (has_x264 and has_aac):
            ok = False
        ffprobe = Path(ff).with_name("ffprobe")
        print(f"ffprobe: {'OK ' + str(ffprobe) if ffprobe.exists() else (shutil.which('ffprobe') or '缺失（有 ffmpeg 时不影响主流程）')}")
    else:
        print("ffmpeg: 缺失 → apt install ffmpeg / brew install ffmpeg，或用 --ffmpeg / NING_VOX_FFMPEG 指定")
        ok = False

    font, fname = find_font()
    if font:
        print(f"中文字体: OK  {font}  ({fname})")
    else:
        print("中文字体: 未找到 → apt install fonts-noto-cjk，或 NING_VOX_FONT=/路径/字体.ttc")
        ok = False

    key_src = find_key()
    if key_src:
        print(f"豆包语音 Key: OK（来源：{key_src}）")
    else:
        print("豆包语音 Key: 未配置（路径 A 需要；可用路径 B 真人录音或路径 C 无声字幕版）")

    if args.tts_test:
        if not key_src:
            print("TTS 试合成: 失败（没有 Key）")
            return 1
        try:
            import doubao_tts as dt
            audio, aligns, err = dt.synthesize("你好，这是一次测试。", dt.DEFAULT_VOICE_SETTINGS)
            if err or not audio:
                print(f"TTS 试合成: 失败 {err or '无音频返回'}")
                return 1
            dur = 0.0
            if aligns and aligns[0].get("words"):
                dur = aligns[0]["words"][-1]["endTime"] - aligns[0]["words"][0]["startTime"]
            print(f"TTS 试合成: OK，{len(audio)} 字节，时长 {dur:.2f} 秒")
        except Exception as e:  # noqa: BLE001
            print(f"TTS 试合成: 失败 {type(e).__name__}: {e}")
            return 1

    print("结论:", "环境就绪，可以开工" if ok else "有阻断项，按上面提示补齐后再开工")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())