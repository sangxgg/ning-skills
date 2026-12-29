#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
发布素材自检与规整（最后一步交付前跑一次）
==========================================
检查 `05-成片/` 是否已经具备直接发抖音（创作者中心）和视频号（视频号助手）的材料：

  成片.mp4            视频（H.264 + AAC / 1920×1080 或 1080×1920）
  封面-竖3x4.png      1200×1600（3:4）→ 抖音「竖封面 3:4」/ 视频号「个人主页卡片 3:4」
  封面-横4x3.png      1600×1200（4:3）→ 抖音「横封面 4:3」/ 视频号「分享卡片 4:3」
  发布文案.md         作品标题（≤30 字）、视频号短标题（6–16 字）、话题（3–5 个）、简介（≤1000 字）

做三件事：
  1. 封面规整：尺寸不是 1200×1600 / 1600×1200 的，按中心裁切缩放成标准尺寸（PNG、RGB）。
     源图比例差太多（如拿 16:9 截帧硬裁 3:4）会报警告，建议重出。
     没做封面时可传 `--from-frame 某帧.jpg`：从这一帧裁出两张封面兜底（会警告，仅作没有生图能力时用）。
  2. 解析 发布文案.md 并校验字数（按平台计数：字母/数字/汉字/空格各算 1 个；抖音标题计数与 JS 长度一致）。
  3. 用 ffprobe 看成片规格，输出一份可复制的自检报告。

用法：
  python3 scripts/publish_pack.py 05-成片
  python3 scripts/publish_pack.py 05-成片 --from-frame 05-成片/预览-0.8s.jpg
  python3 scripts/publish_pack.py 05-成片 --ffprobe /path/to/ffprobe

退出码：0 = 全部通过；1 = 有 ✗ 项（按提示补齐后重跑）。⚠ 只是提醒，不拦截。

依赖：Pillow；ffprobe 可选（找不到就跳过成片规格检查，只提示）。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image
except Exception:  # pragma: no cover
    sys.exit("需要 Pillow：pip install pillow")

COVER_TALL = ("封面-竖3x4.png", 1200, 1600, "抖音竖封面 3:4 / 视频号个人主页卡片 3:4")
COVER_WIDE = ("封面-横4x3.png", 1600, 1200, "抖音横封面 4:3 / 视频号分享卡片 4:3")
COPY_NAME = "发布文案.md"
VIDEO_NAME = "成片.mp4"

TITLE_MAX = 30
SHORT_MIN, SHORT_MAX = 6, 16
DESC_MAX = 1000
TOPIC_MIN, TOPIC_MAX = 3, 5

OK, BAD, WARN = "✓", "✗", "⚠"


def _executable(p):
    return bool(p) and os.path.isfile(p) and os.access(p, os.X_OK)


def find_ffmpeg(cli=None):
    """找 ffmpeg（与 build_video.py 同一批候选路径）。"""
    cands = [cli, os.environ.get("NING_VOX_FFMPEG"), os.environ.get("FFMPEG"), shutil.which("ffmpeg"),
             "/usr/bin/ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg",
             "/Users/lee/Library/Application Support/bilibili/ffmpeg/ffmpeg",
             str(Path.home() / ".config/ning-vox/ffmpeg")]
    for c in cands:
        if _executable(c):
            return c
    return None


def find_ffprobe(cli=None, ffmpeg=None):
    """找 ffprobe；没有就退回 ffmpeg -i 解析。返回 (ffprobe 或 None, ffmpeg 或 None)。"""
    cands = [cli, os.environ.get("NING_VOX_FFPROBE"), shutil.which("ffprobe")]
    if ffmpeg:
        cands.append(os.path.join(os.path.dirname(ffmpeg), "ffprobe"))
    for c in cands:
        if _executable(c):
            return c, ffmpeg
    return None, ffmpeg


def _probe_ffmpeg_i(ffmpeg, path):
    """没有 ffprobe 时，解析 `ffmpeg -i` 的 stderr（Duration / Video / Audio 行）。"""
    out = {"duration": None, "width": None, "height": None, "vcodec": None, "acodec": None}
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=60)
    except Exception:
        return out
    err = r.stderr or ""
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if m:
        out["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video:\s*([A-Za-z0-9_]+).*?(\d{2,5})x(\d{2,5})", err)
    if m:
        out["vcodec"] = m.group(1).lower()
        out["width"], out["height"] = int(m.group(2)), int(m.group(3))
    m = re.search(r"Audio:\s*([A-Za-z0-9_]+)", err)
    if m:
        out["acodec"] = m.group(1).lower()
    return out


def probe(ffprobe, ffmpeg, path):
    """返回 dict：duration / width / height / vcodec / acodec（取不到为 None）。"""
    out = {"duration": None, "width": None, "height": None, "vcodec": None, "acodec": None}
    if not ffprobe:
        return _probe_ffmpeg_i(ffmpeg, path) if ffmpeg else out
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=60)
        data = json.loads(r.stdout or "{}")
    except Exception:
        return _probe_ffmpeg_i(ffmpeg, path) if ffmpeg else out
    fmt = data.get("format") or {}
    try:
        out["duration"] = float(fmt.get("duration") or 0) or None
    except Exception:
        pass
    for st in data.get("streams") or []:
        if st.get("codec_type") == "video" and out["width"] is None:
            out["width"], out["height"] = st.get("width"), st.get("height")
            out["vcodec"] = st.get("codec_name")
        elif st.get("codec_type") == "audio" and out["acodec"] is None:
            out["acodec"] = st.get("codec_name")
    return out


def fit_fill(img, tw, th):
    """按比例放大铺满，再中心裁到目标尺寸。返回 (图, 源图宽高比与目标宽高比的偏差比例)。"""
    img = img.convert("RGB")
    w, h = img.size
    src_ar, dst_ar = w / h, tw / th
    scale = max(tw / w, th / h)
    nw, nh = max(tw, int(round(w * scale))), max(th, int(round(h * scale)))
    img = img.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - tw) // 2, (nh - th) // 2
    img = img.crop((x, y, x + tw, y + th))
    diff = abs(src_ar - dst_ar) / dst_ar
    return img, diff


def handle_cover(path, tw, th, frame_path, label, errors, warns):
    """规整/生成一张封面。返回 '({w}×{h})' 或 None。"""
    if not os.path.isfile(path) and frame_path:
        try:
            src = Image.open(frame_path)
        except Exception as e:
            errors.append(f"{os.path.basename(path)}：找不到，且 --from-frame 打不开（{e}）"); return None
        img, diff = fit_fill(src, tw, th)
        img.save(path, "PNG")
        warns.append(f"{os.path.basename(path)} 没有现成封面，已用 {os.path.basename(frame_path)} 裁出兜底（{tw}×{th}，仅限没有生图能力时用）")
        return f"{tw}×{th}"
    if not os.path.isfile(path):
        errors.append(f"缺 {os.path.basename(path)}（{label}；要求 {tw}×{th}）"); return None
    try:
        img = Image.open(path)
        w, h = img.size
    except Exception as e:
        errors.append(f"{os.path.basename(path)} 打不开或已损坏（{e}）"); return None
    if (w, h) == (tw, th):
        if img.format != "PNG" or img.mode not in ("RGB", "RGBA"):
            img.convert("RGB").save(path, "PNG")
        return f"{w}×{h}"
    out, diff = fit_fill(img, tw, th)
    out.save(path, "PNG")
    if diff > 0.15:
        warns.append(f"{os.path.basename(path)} 原图 {w}×{h} 比例差得多，已中心裁到 {tw}×{th}（会裁掉一部分内容，建议按 {tw}×{th} 重出一张）")
    else:
        warns.append(f"{os.path.basename(path)} 原图 {w}×{h} 已规整为 {tw}×{th} PNG")
    return f"{tw}×{th}"


def cn_len(s):
    """平台计数口径：字母 / 数字 / 汉字 / 空格 / 标点各算 1（等价于 JS 字符串长度，BMP 内字符）。"""
    return len(s)


def parse_copy(path, errors, warns):
    """解析 发布文案.md → dict(title, short, topics, desc) 并校验。"""
    if not os.path.isfile(path):
        errors.append(f"缺 {COPY_NAME}（作品标题 / 视频号短标题 / 话题 / 简介）")
        return None
    try:
        text = open(path, encoding="utf-8").read()
    except Exception as e:
        errors.append(f"{COPY_NAME} 读不出来（{e}）")
        return None
    lines = text.splitlines()
    fields, desc_lines, in_desc = {}, [], False
    for ln in lines:
        if re.match(r"^\s*#{1,3}\s+简介\s*$", ln):
            in_desc = True
            continue
        if in_desc and re.match(r"^\s*#{1,3}\s+", ln):
            in_desc = False
        if in_desc:
            desc_lines.append(ln)
            continue
        m = re.match(r"^\s*[-*]?\s*(作品标题|视频号短标题|短标题|话题)\s*[:：]\s*(.*?)\s*$", ln)
        if m:
            key = "短标题" if m.group(1) == "视频号短标题" else m.group(1)
            fields[key] = m.group(2).strip()
    desc = "\n".join(desc_lines).strip()

    title = fields.get("作品标题")
    short = fields.get("短标题")
    topics_raw = fields.get("话题")

    if not title:
        errors.append(f"{COPY_NAME}：缺「- 作品标题：…」")
    else:
        n = cn_len(title)
        if n > TITLE_MAX:
            errors.append(f"作品标题 {n}/{TITLE_MAX} 字，超了 {n - TITLE_MAX} 字（抖音标题上限 30 字）")
        if n == 0:
            errors.append("作品标题为空")

    if not short:
        errors.append(f"{COPY_NAME}：缺「- 视频号短标题：…」（视频号短标题 6–16 字）")
    else:
        n = cn_len(short)
        if not (SHORT_MIN <= n <= SHORT_MAX):
            errors.append(f"视频号短标题「{short}」{n} 字，要求 {SHORT_MIN}–{SHORT_MAX} 字（超了会被视频号助手拒绝；去空格/虚词，数字用阿拉伯数字，如「Claude Code之父12招」）")

    topics = []
    if not topics_raw:
        errors.append(f"{COPY_NAME}：缺「- 话题：#话题1 #话题2 …」（{TOPIC_MIN}–{TOPIC_MAX} 个）")
    else:
        for t in topics_raw.split():
            if not re.match(r"^#[^\s#]+$", t):
                errors.append(f"话题「{t}」格式不对：每个都要是 #紧接文字、中间没有空格或第二个 #")
            topics.append(t)
        if not (TOPIC_MIN <= len(topics) <= TOPIC_MAX):
            errors.append(f"话题 {len(topics)} 个，要求 {TOPIC_MIN}–{TOPIC_MAX} 个")
        if len(set(topics)) != len(topics):
            warns.append("话题有重复")

    if not desc:
        errors.append(f"{COPY_NAME}：缺「## 简介」正文（视频号叫视频描述，抖音叫作品描述）")
    else:
        if re.search(r"#[^\s#]+", desc):
            warns.append("简介正文里出现了 #话题：话题请只写在「- 话题：」那一行，发布时脚本/助手会把它拼到简介最后")
        n = cn_len(desc)
        total = n + (1 + cn_len(" ".join(topics)) if topics else 0)
        if total > DESC_MAX:
            errors.append(f"简介 {n} 字 + 话题 {cn_len(' '.join(topics))} 字 = {total} 字，超过 {DESC_MAX} 字上限（删 {total - DESC_MAX} 字）")
    return {"title": title, "short": short, "topics": topics, "desc": desc}


def main():
    ap = argparse.ArgumentParser(description="发布素材自检与规整（成片 / 双封面 / 发布文案.md）")
    ap.add_argument("dir", help="05-成片 目录（或含这几个文件的目录）")
    ap.add_argument("--from-frame", default=None, help="没有封面时，用这一帧裁出 4:3 与 3:4 封面兜底（没有生图能力时才用）")
    ap.add_argument("--ffprobe", default=None, help="ffprobe 路径（默认自动找）")
    args = ap.parse_args()

    d = args.dir
    if not os.path.isdir(d):
        sys.exit(f"目录不存在：{d}")

    errors, warns = [], []
    print(f"\n发布素材自检｜{d}\n")

    # 1. 成片
    vp = os.path.join(d, VIDEO_NAME)
    ffmpeg = find_ffmpeg()
    ffprobe, ffmpeg = find_ffprobe(args.ffprobe, ffmpeg)
    if not os.path.isfile(vp):
        errors.append(f"缺 {VIDEO_NAME}")
        print(f"{BAD} {VIDEO_NAME}　缺文件")
    else:
        info = probe(ffprobe, ffmpeg, vp)
        mb = os.path.getsize(vp) / 1024 / 1024
        dur = info["duration"]
        w, h = info["width"], info["height"]
        parts = []
        parts.append(f"{dur:.1f}s" if dur else "时长未知")
        parts.append(f"{w}×{h}" if w else "分辨率未知")
        vc, ac = info["vcodec"], info["acodec"]
        parts.append(f"{vc or '?'}+{ac}" if ac else f"{vc or '?'}（无音轨）")
        parts.append(f"{mb:.1f}MB")
        print(f"{OK} {VIDEO_NAME}　" + "｜".join(parts))
        if not ffprobe and not ffmpeg:
            warns.append("没找到 ffprobe / ffmpeg，跳过成片规格检查（可用 --ffprobe 指定，或装 ffmpeg）")
        elif not ffprobe and not info["width"]:
            warns.append("没找到 ffprobe，ffmpeg 也没解析出成片规格（可装 ffmpeg 或用 --ffprobe 指定）")
        else:
            if not w or not h:
                errors.append(f"{VIDEO_NAME} 读不到视频流（不是有效 MP4？）")
            else:
                if (w, h) not in ((1920, 1080), (1080, 1920)):
                    warns.append(f"{VIDEO_NAME} 分辨率 {w}×{h} 不是 1920×1080 / 1080×1920（平台能传，但建议 1080p）")
            if vc and vc != "h264":
                warns.append(f"{VIDEO_NAME} 视频编码是 {vc}，建议 H.264（h264）")
            if ac is None:
                warns.append("成片无音轨（路径 C 纯无声版）：可发布，但平台不显示声音，请确认这是用户选过的版本")
            if dur is not None and dur < 3:
                errors.append(f"{VIDEO_NAME} 只有 {dur:.1f} 秒，不像成片")

    # 2. 封面
    frame = args.from_frame
    if frame and not os.path.isfile(frame):
        warns.append(f"--from-frame 给的 {frame} 不存在，忽略")
        frame = None
    tall_path = os.path.join(d, COVER_TALL[0])
    wide_path = os.path.join(d, COVER_WIDE[0])
    for path, (name, tw, th, label) in ((tall_path, COVER_TALL), (wide_path, COVER_WIDE)):
        size = handle_cover(path, tw, th, frame, label, errors, warns)
        if size:
            print(f"{OK} {name}　{size}｜{label}")
        else:
            print(f"{BAD} {name}　缺文件或打不开（{tw}×{th}）")

    # 3. 发布文案
    copy = parse_copy(os.path.join(d, COPY_NAME), errors, warns)
    if copy is not None:
        t = copy["title"] or ""
        s = copy["short"] or ""
        tp = " ".join(copy["topics"])
        total = cn_len(copy["desc"]) + (1 + cn_len(tp) if tp else 0)
        line = (f"作品标题 {cn_len(t)}/{TITLE_MAX}｜视频号短标题 {cn_len(s)}/{SHORT_MAX}｜"
                f"话题 {len(copy['topics'])} 个｜描述 {total}/{DESC_MAX}")
        # 只有整份文案都没硬伤时打 ✓，否则在汇总里列出问题
        print(f"{OK if not any(COPY_NAME in e or '标题' in e or '话题' in e or '简介' in e for e in errors) else BAD} {COPY_NAME}　{line}")

    if warns:
        print("\n提醒：")
        for wmsg in warns:
            print(f"  {WARN} {wmsg}")
    if errors:
        print("\n要修的地方：")
        for emsg in errors:
            print(f"  {BAD} {emsg}")
        print("\n结果：未通过（按上面改完再跑一次）\n")
        sys.exit(1)
    print("\n结果：全部通过，可以按本机 抖音发布-Handoff / 视频号发布-Handoff（/Users/lee/商业/视频加工/）直接发布\n")
    print("发布时字段怎么填：作品标题 → 抖音「作品标题」；视频号短标题 → 视频号「短标题」；"
          "描述 = 简介正文 + 空一行 + 话题那行（纯文本 #话题，不用话题芯片）\n")


if __name__ == "__main__":
    main()