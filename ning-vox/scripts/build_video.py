#!/usr/bin/env python3
"""按 timeline.json 合成 VOX 讲解视频：镜头（静帧运动 / 视频片段）+ 字幕条 + 章节标 + 画面文字牌 + 音轨。

用法：
    python3 scripts/build_video.py --timeline 03-画面/timeline.json --audio 02-旁白/带BGM.wav \
        --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt
    python3 scripts/build_video.py --timeline 03-画面/timeline-trial.json --audio 02-旁白/旁白定稿.wav \
        --total 17 --out 05-成片/试片-17s.mp4                 # 试片：--total = 最后一镜的 end，镜头只放前几镜
    python3 scripts/build_video.py --timeline 03-画面/timeline.json --audio 04-配乐/bgm.m4a \
        --total 60 --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt  # 路径 C：无旁白，有 BGM
    python3 scripts/build_video.py --timeline 03-画面/timeline.json --total 60 \
        --out 05-成片/成片.mp4 --srt 05-成片/字幕.srt             # 路径 C：纯无声（字幕写在 timeline 里）
    python3 scripts/build_video.py --timeline 03-画面/timeline.json --manifest 02-旁白/manifest.json --preview-at 1.0,7.5

规则：
- shots 必须从 0 开始、首尾相接、文件存在且能解码：图片打不开、clip 解码不出视频帧（含只有音轨的 MP4）都会指出镜号并退出，不补黑帧。
- clip 不足镜头时长会循环播放；静帧预览（--preview-at）对 clip 走同样的循环取帧，短 clip 不会出黑图。
- 渲染中途读不到帧（clip 损坏等）按镜号报错并删掉半截输出，不留看似成功的成片。
- 导出 --srt 时按成片时长裁切：超出总时长的字幕条丢弃，跨尾的截断到成片结尾。
- 字幕来源：timeline 的 subtitles → --manifest 自动生成 → 都没有就报错（路径 C 必须把字幕写进 timeline；不要字幕加 --no-subtitles）。
- 总时长：--total 优先；否则 min(音轨时长, 镜头结尾)；无音轨时 = 镜头结尾（不再自动加尾巴）。--total 超过镜头结尾或长于音轨都会报错。

timeline.json 字段（路径相对 timeline.json 所在目录）：
{
  "size": [1920, 1080], "fps": 30, "style": "vox",       // vox | origami | excalidraw | sticker | plain（兼容旧写法 collage | paper | swiss）
  "step_fps": 0,                                          // 可选：镜头运动按 N fps 步进（如 12 = 定格顿挫感；0/不写 = 每帧连续）
  "shots": [
    {"start": 0.0, "end": 7.5, "image": "镜01.png", "motion": "zoom_in", "zoom": 0.06},
    {"start": 7.5, "end": 14.2, "clip": "镜头02.mp4"}
  ],
  "subtitles": [{"start": 0.2, "end": 3.0, "text": "我们大多数人怎么用 AI？", "highlight": ["AI"]}],
  "chips": [{"start": 7.5, "end": 14.2, "num": "1", "label": "交代任务"}],
  "labels": [{"start": 1.0, "end": 6.5, "text": "只问一句", "x": 0.5, "y": 0.28, "size": 64,
              "color": "#c63426", "bg": "paper", "angle": 0}]
}
labels 的 bg：paper（米白撕纸）/ box（深色圆角块）/ marker（荧光笔色带，默认 Vox 黄 #ffe066，可用 "marker_color" 换色，
  如朱红 #c63426）/ none（描边字）。
labels 可选：enter="slap" 拍上入场（1.06→0.97→1.01→1.0，12fps 步进）；jitter=1.5 种子手摆微抖（±px，6fps，帧间确定）。
timeline 顶层可选 "sfx": [{"t": 1.2, "kind": "paper_slap", "gain_db": 0}]（配合 mix_bgm.py --sfx-from 使用）。
motion: static | zoom_in | zoom_out | pan_lr | pan_rl | zoom_in_pan；clip 忽略 motion（不足时长循环）。
labels 的 angle：旋转角度（度，正数 = 逆时针 / 左低右高，负数 = 顺时针 / 左高右低），
底图纸面是斜的就填成和纸面平行（同一张纸上的标签用同一个角度）；不写或 0 = 水平。

有旁白时字幕也可以不写：传 --manifest 02-旁白/manifest.json，自动按语气段拆句并按字数分配时间；
无旁白（路径 C）没有 manifest，必须把 subtitles 写进 timeline.json。
依赖：Pillow、ffmpeg（PATH 或 FFMPEG / NING_VOX_FFMPEG 环境变量，或 --ffmpeg）。
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import vox_fx  # 同目录的确定性动效工具（白剪边/撕边/拍上入场/种子抖动）

# ---------------- 常量与样式 ----------------

INK = (28, 25, 22)
CREAM = (246, 239, 224)
RED = (198, 52, 38)
PAPER_ORANGE = (217, 138, 43)
HIGHLIGHT = {
    "vox": "#c63426", "origami": "#d98a2b", "excalidraw": "#e07a1f", "sticker": "#ff5a36", "plain": "#ffd166",
}
# 画风名（旧时间线里的写法自动映射到新名字：编辑拼贴→vox、纸艺→origami、瑞士手绘→excalidraw）
STYLE_ALIASES = {"collage": "vox", "paper": "origami", "swiss": "excalidraw", "comic": "plain"}


def norm_style(s):
    s = (s or "plain").strip().lower()
    return STYLE_ALIASES.get(s, s)
SANS_CANDIDATES = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("C:/Windows/Fonts/msyhbd.ttc", 0),
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("C:/Windows/Fonts/simhei.ttf", 0),
]
FF_CANDIDATES = [
    "/usr/bin/ffmpeg",
    "/opt/homebrew/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
    "/Users/lee/Library/Application Support/bilibili/ffmpeg/ffmpeg",
    str(Path.home() / ".config/ning-vox/ffmpeg"),
]


def find_ffmpeg(cli=None):
    for c in (cli, os.environ.get("NING_VOX_FFMPEG"), os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if c and Path(c).exists():
            return str(c)
    for c in FF_CANDIDATES:
        if Path(c).exists():
            return c
    raise SystemExit("找不到 ffmpeg：请安装（apt install ffmpeg / brew install ffmpeg），或用 --ffmpeg 指定路径")


def find_font(cli=None):
    for c in (cli, os.environ.get("NING_VOX_FONT")):
        if c and Path(c).exists():
            return c, 0
    for c, idx in SANS_CANDIDATES:
        if Path(c).exists():
            return c, idx
    raise SystemExit("找不到中文字体：请安装 Noto CJK / 指定 --font 路径（.ttc 可加 --font-index）")


def load_font(path, index, size):
    try:
        return ImageFont.truetype(path, size, index=index)
    except Exception:
        return ImageFont.truetype(path, size)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def hex_rgb(s):
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


# ---------------- 撕纸 / 文字工具 ----------------

def torn_paper(w, h, color=CREAM, seed=0, torn=5, rim=True):
    rng = random.Random(seed)
    t = min(torn, max(2, w // 20))
    pts, step = [], 16
    for x in range(0, w, step):
        pts.append((x, rng.randint(0, t)))
    for y in range(0, h, step):
        pts.append((w - 1 - rng.randint(0, t), y))
    for x in range(w, 0, -step):
        pts.append((x, h - 1 - rng.randint(0, t)))
    for y in range(h, 0, -step):
        pts.append((rng.randint(0, t), y))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    base = Image.new("RGB", (w, h), color)
    noise = Image.effect_noise((w, h), 5).convert("RGB")
    base = Image.blend(base, noise, 0.035)
    im = base.convert("RGBA")
    if rim:
        rc = tuple(int(c * 0.45 + 255 * 0.55) for c in color)
        rim_im = Image.new("RGBA", (w, h), rc + (255,))
        rim_im.putalpha(mask)
        im.putalpha(mask.filter(ImageFilter.MinFilter(5)))
        rim_im.alpha_composite(im)
        return rim_im
    im.putalpha(mask)
    return im


def with_shadow(sprite, blur=8, off=(4, 6), alpha=110):
    pad = blur * 2 + max(abs(off[0]), abs(off[1]))
    canvas = Image.new("RGBA", (sprite.width + pad * 2, sprite.height + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    a = sprite.split()[3].point(lambda v: int(v * alpha / 255))
    sh.paste(Image.new("RGBA", sprite.size, (0, 0, 0, 255)), (pad + off[0], pad + off[1]), a)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(sh)
    canvas.alpha_composite(sprite, (pad, pad))
    return canvas, pad


def split_hl(text, highlights):
    if not highlights:
        return [(text, False)]
    marks = [False] * len(text)
    for h in highlights:
        if not h:
            continue
        start = 0
        while True:
            i = text.find(h, start)
            if i < 0:
                break
            for k in range(i, i + len(h)):
                marks[k] = True
            start = i + len(h)
    out, s = [], 0
    for i in range(1, len(text) + 1):
        if i == len(text) or marks[i] != marks[s]:
            out.append((text[s:i], marks[s]))
            s = i
    return out


def wrap_lines(text, font, max_w):
    no_start = "，。、；：！？）」』》…,.;:!?)"
    lines = []
    for para in text.split("\n"):
        tokens = re.findall(r"[A-Za-z0-9_.%+\-]+|.", para)
        cur, cur_w = "", 0.0
        for tk in tokens:
            tw = font.getlength(tk)
            if cur and cur_w + tw > max_w and tk not in no_start:
                lines.append(cur)
                cur, cur_w = tk, tw
            else:
                cur += tk
                cur_w += tw
        if cur:
            lines.append(cur)
    return lines or [""]


def rich_block(lines, font, color, hl_color, highlights, line_gap):
    """把若干行文字画成 RGBA 图（支持关键词高亮）。"""
    asc, desc = font.getmetrics()
    line_gap = int(round(line_gap))
    line_h = asc + desc + line_gap
    max_w = max(int(font.getlength(ln)) for ln in lines) + 6
    im = Image.new("RGBA", (max_w, line_h * len(lines)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        x = 0
        y = i * line_h + asc
        for seg, is_hl in split_hl(ln, highlights):
            d.text((x, y), seg, font=font, fill=tuple(hl_color if is_hl else color) + (255,), anchor="ls")
            x += font.getlength(seg)
    return im


def rounded_box(w, h, radius, fill):
    box = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=fill)
    return box


# ---------------- 渲染器 ----------------

class Renderer:
    def __init__(self, tl, base_dir, W, H, fps, font_path, font_index, ffmpeg):
        self.tl, self.base, self.W, self.H, self.fps = tl, Path(base_dir), W, H, fps
        self.ff = ffmpeg
        self.u = min(W, H) / 1080.0
        self.font_path, self.font_index = font_path, font_index
        self.style = norm_style(tl.get("style", "plain"))
        self.step_fps = float(tl.get("step_fps", 0) or 0)   # 镜头运动步进帧率（12 = 定格顿挫感；0 = 连续）
        self.hl_color = hex_rgb(tl.get("highlight_color") or HIGHLIGHT.get(self.style, HIGHLIGHT["plain"]))
        self.shots = sorted(tl.get("shots", []), key=lambda s: s["start"])
        self.images = {}
        for i, s in enumerate(self.shots):
            if "image" in s and "clip" not in s:
                self.images[i] = Image.open(self._p(s["image"])).convert("RGB")
        self.subs = sorted(tl.get("subtitles", []) or [], key=lambda s: s["start"])
        self.chips = sorted(tl.get("chips", []) or [], key=lambda s: s["start"])
        self.labels = sorted(tl.get("labels", []) or [], key=lambda s: s["start"])
        self.sprite_cache = {}
        self.clip_procs = {}
        self.total = None
        self.cur_t = 0.0

    def _p(self, rel):
        p = Path(rel)
        return p if p.is_absolute() else (self.base / p)

    def font(self, size):
        return load_font(self.font_path, self.font_index, max(8, int(round(size))))

    # ---- 镜头 ----
    def shot_at(self, t):
        for i, s in enumerate(self.shots):
            if s["start"] <= t < s["end"]:
                return i, s
        if self.shots:
            if t < self.shots[0]["start"]:
                return 0, self.shots[0]
            return len(self.shots) - 1, self.shots[-1]
        return None, None

    def _crop_motion(self, img, p, motion, zoom):
        w, h = img.size
        scale = max(self.W / w, self.H / h)
        z, cx, cy = 1.0, 0.0, 0.0
        if motion == "zoom_in":
            z = 1 + zoom * p
        elif motion == "zoom_out":
            z = 1 + zoom * (1 - p)
        elif motion == "pan_lr":
            z, cx = 1 + zoom, -1 + 2 * p
        elif motion == "pan_rl":
            z, cx = 1 + zoom, 1 - 2 * p
        elif motion == "zoom_in_pan":
            z, cx = 1 + zoom * p, -0.5 + p
        vis_w = self.W / (scale * z)   # 画布宽 /(缩放比×镜头推近倍数) = 原图里要截的区域宽（原写法 w/(scale*z) 在成图比画布大时永远不推近）
        vis_h = vis_w * self.H / self.W
        if vis_h > h:
            vis_h = h
            vis_w = vis_h * self.W / self.H
        slack_x = max(0.0, (w - vis_w) / 2)
        slack_y = max(0.0, (h - vis_h) / 2)
        mx = w / 2 + cx * slack_x
        my = h / 2 + cy * slack_y
        box = (mx - vis_w / 2, my - vis_h / 2, mx + vis_w / 2, my + vis_h / 2)
        return img.crop(tuple(int(round(v)) for v in box)).resize((self.W, self.H), Image.Resampling.BILINEAR)

    @staticmethod
    def _read_exact(stream, n):
        """从管道读满 n 字节；提前 EOF 返回 None，不拿黑帧凑数。"""
        chunks, got = [], 0
        while got < n:
            b = stream.read(n - got)
            if not b:
                return None
            chunks.append(b)
            got += len(b)
        return b"".join(chunks)

    def _clip_frame(self, idx, shot, t, single=False):
        rel_t = max(0.0, t - shot["start"])
        dur = shot["end"] - shot["start"]
        clip = str(self._p(shot["clip"]))
        vf = f"scale={self.W}:{self.H}:force_original_aspect_ratio=increase,crop={self.W}:{self.H},fps={self.fps}"
        nbytes = self.W * self.H * 3
        if single:
            # 预览走和正式渲染一样的循环取帧：短 clip 在 rel_t 超过自身时长时循环回开头，不会给黑图
            cmd = [self.ff, "-v", "error", "-stream_loop", "-1", "-i", clip, "-an", "-vf", vf,
                   "-ss", f"{rel_t:.3f}", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
            r = subprocess.run(cmd, capture_output=True)
            out = r.stdout or b""
            if len(out) < nbytes:
                err = (r.stderr or b"").decode("utf-8", "replace").strip()
                first = err.splitlines()[0] if err else f"只解出 {len(out)} 字节"
                raise SystemExit(f"镜{idx + 1}（clip）在 {t:.2f}s 读不到画面：{clip}（{first}）")
            return Image.frombytes("RGB", (self.W, self.H), out[:nbytes])
        proc = self.clip_procs.get(idx)
        if proc is None:
            self._close_other_clips(idx)
            cmd = [self.ff, "-v", "error", "-stream_loop", "-1", "-i", clip, "-t", f"{dur + 0.5:.3f}",
                   "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.clip_procs[idx] = proc
        buf = self._read_exact(proc.stdout, nbytes)
        if buf is None:
            raise SystemExit(
                f"镜{idx + 1}（clip）在 {t:.2f}s 解码中断，读不到画面：{clip}\n"
                f"  多半是这个 clip 只有音频没有视频、或已损坏。请重新导出该镜；不会写出成片。")
        return Image.frombytes("RGB", (self.W, self.H), buf)

    def _close_other_clips(self, keep):
        for k in list(self.clip_procs):
            if k != keep:
                p = self.clip_procs.pop(k)
                try:
                    p.kill()
                    p.wait(timeout=2)
                except Exception:
                    pass

    def shot_frame(self, t, single=False):
        idx, s = self.shot_at(t)
        if s is None:
            return Image.new("RGB", (self.W, self.H), (16, 16, 16))
        if "clip" in s:
            if single:
                return self._clip_frame(idx, s, t, single=True)
            return self._clip_frame(idx, s, t)
        img = self.images.get(idx)
        if img is None:
            img = Image.open(self._p(s["image"])).convert("RGB")
            self.images[idx] = img
        if not single:
            self._close_other_clips(None)
        dur = max(1e-6, s["end"] - s["start"])
        tt = t - s["start"]
        if self.step_fps > 0:
            # 动作按 step_fps 步进（如 12fps 放在 30fps 时间线上）：每 1/step_fps 秒才动一格，保留手作顿挫感
            tt = math.floor(tt * self.step_fps + 1e-6) / self.step_fps
        p = clamp(tt / dur)
        return self._crop_motion(img, p, s.get("motion", "zoom_in"), float(s.get("zoom", 0.06)))

    # ---- 覆盖层 ----
    def _visible(self, items, t):
        cur = None
        for it in items:
            if it["start"] <= t:
                if it.get("end") is None or t < it["end"]:
                    cur = it
            elif it["start"] > t:
                break
        return cur

    def subtitle_sprite(self, text, highlights):
        key = ("sub", text, tuple(highlights or []))
        if key in self.sprite_cache:
            return self.sprite_cache[key]
        u = self.u
        size = 44 * u
        font = self.font(size)
        padx, pady = int(30 * u), int(14 * u)
        max_w = self.W * (0.74 if self.W > self.H else 0.82) - 2 * padx
        lines = wrap_lines(text, font, max_w)
        gap = 10 * u
        paper_style = self.style in ("vox", "origami")
        ink = INK if paper_style else (250, 248, 242)
        block = rich_block(lines, font, ink, self.hl_color, highlights or [], gap)
        if paper_style:
            paper = torn_paper(block.width + 2 * padx, block.height + 2 * pady, CREAM,
                               seed=int(hashlib.md5(text.encode()).hexdigest()[:6], 16), torn=5)
            paper.alpha_composite(block, (padx, pady))
            spr, pad = with_shadow(paper, blur=8, off=(4, 6), alpha=100)
        else:
            box = rounded_box(block.width + 2 * padx, block.height + 2 * pady, int(14 * u), (18, 18, 18, 185))
            box.alpha_composite(block, (padx, pady))
            spr, pad = box, 0
        self.sprite_cache[key] = (spr, pad)
        return spr, pad

    def chip_sprite(self, chip):
        key = ("chip", chip.get("num", ""), chip.get("label", ""))
        if key in self.sprite_cache:
            return self.sprite_cache[key]
        u = self.u
        num, label = str(chip.get("num", "") or ""), str(chip.get("label", "") or "")
        if self.style in ("vox", "origami"):
            side = int(86 * u)
            nf = self.font(54 * u)
            lf = self.font(38 * u)
            parts = []
            if num:
                sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
                d = ImageDraw.Draw(sq)
                d.rounded_rectangle((0, 0, side - 1, side - 1), radius=int(6 * u), fill=RED + (255,))
                if num:
                    d.text((side / 2, side / 2), num, font=nf, fill=(255, 252, 245, 255), anchor="mm")
                parts.append(sq)
            if label:
                lb = rich_block([label], lf, INK, self.hl_color, [], 0)
                tp = torn_paper(lb.width + int(28 * u) * 2, side, CREAM,
                                seed=sum(map(ord, label)) % 9999, torn=4)
                tp.alpha_composite(lb, (int(28 * u), (side - lb.height) // 2))
                parts.append(tp)
            gap = int(10 * u)
            w = sum(p.width for p in parts) + gap * max(0, len(parts) - 1)
            spr = Image.new("RGBA", (w, side), (0, 0, 0, 0))
            x = 0
            for p in parts:
                spr.alpha_composite(p, (x, (side - p.height) // 2))
                x += p.width + gap
            spr, pad = with_shadow(spr, blur=7, off=(3, 5), alpha=100)
        else:
            txt = (num + " · " + label) if (num and label) else (num or label)
            bf = self.font(38 * u)
            blk = rich_block([txt], bf, (255, 252, 245), self.hl_color, [], 0)
            box = rounded_box(blk.width + int(44 * u), blk.height + int(24 * u), int(12 * u), (18, 18, 18, 190))
            box.alpha_composite(blk, (int(22 * u), int(12 * u)))
            spr, pad = box, 0
        self.sprite_cache[key] = (spr, pad)
        return spr, pad

    def label_sprite(self, label):
        highlights = label.get("highlight") or []
        angle = float(label.get("angle", 0) or 0)
        key = ("label", label.get("text", ""), tuple(highlights), label.get("bg", "paper"),
               label.get("color", ""), label.get("marker_color", ""),
               round(float(label.get("size", 56)) * self.u), round(angle, 1))
        if key in self.sprite_cache:
            return self.sprite_cache[key]
        u = self.u
        fsize = float(label.get("size", 56)) * u
        font = self.font(fsize)
        color = hex_rgb(label.get("color", "#1c1916"))
        bg = label.get("bg", "paper")
        lines = wrap_lines(label["text"], font, self.W * 0.7)
        gap = 8 * u
        block = rich_block(lines, font, color, self.hl_color, highlights, gap)
        if bg == "paper":
            padx, pady = int(24 * u), int(12 * u)
            paper = torn_paper(block.width + 2 * padx, block.height + 2 * pady, CREAM,
                               seed=sum(map(ord, label["text"])) % 9999, torn=4)
            paper.alpha_composite(block, (padx, pady))
            spr, pad = with_shadow(paper, blur=7, off=(3, 5), alpha=100)
        elif bg == "box":
            padx, pady = int(22 * u), int(12 * u)
            box = rounded_box(block.width + 2 * padx, block.height + 2 * pady, int(10 * u), (18, 18, 18, 185))
            spr = box
            if color == INK:
                block2 = rich_block(lines, font, (250, 248, 242), self.hl_color, highlights, gap)
                spr.alpha_composite(block2, (padx, pady))
            else:
                spr.alpha_composite(block, (padx, pady))
            pad = 0
        elif bg == "marker":
            # 荧光笔色带：半透明色块垫在字下，两端斜切、上下略超出文字，像用荧光笔划了一道
            padx, pady = int(20 * u), int(9 * u)
            mcol = hex_rgb(label.get("marker_color", "#ffe066"))
            w_, h_ = block.width + 2 * padx, block.height + 2 * pady
            spr = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
            d = ImageDraw.Draw(spr)
            top, bot = int(h_ * 0.16), int(h_ * 0.95)
            skew = max(2, int(7 * u))
            d.polygon([(skew, top), (w_, top), (w_ - skew, bot), (0, bot)], fill=tuple(mcol) + (170,))
            spr.alpha_composite(block, (padx, pady))
            pad = 0
        else:  # none：字带浅描边
            pad = int(4 * u)
            spr = Image.new("RGBA", (block.width + 2 * pad, block.height + 2 * pad), (0, 0, 0, 0))
            halo = block.filter(ImageFilter.MaxFilter(5)).point(lambda v: int(v))
            halo_dark = Image.new("RGBA", halo.size, (250, 248, 242, 0))
            halo_dark.putalpha(halo.split()[3])
            spr.alpha_composite(halo_dark, (pad, pad))
            spr.alpha_composite(block, (pad, pad))
        if angle:
            # 让标签跟倾斜的纸面/底图平行：angle>0 逆时针（左低右高），<0 顺时针（左高右低）
            spr = spr.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            pad = pad + int(4 * u)
        self.sprite_cache[key] = (spr, pad)
        return spr, pad

    def overlay(self, frame, t):
        W, H, u = self.W, self.H, self.u
        # labels
        for lb in self.labels:
            if not (lb.get("start", 0) <= t < lb.get("end", 1e9)):
                continue
            spr, pad = self.label_sprite(lb)
            cx, cy = lb["x"] * W, lb["y"] * H
            start = lb.get("start", 0)
            # 可选：种子手摆微抖（静止元素 6fps）；enter="slap" 拍上入场（1.06→0.97→1.01→1.0，12fps）
            dx = dy = 0.0
            jit = float(lb.get("jitter", 0) or 0)
            if jit > 0:
                jx, jy, _ = vox_fx.jitter(lb.get("text", "") + str(lb.get("x", 0)), t, amp=jit, fps=6)
                dx, dy = jx * u, jy * u
            if lb.get("enter") == "slap":
                sc, lift = vox_fx.slap_state(t, start, fps=12)
                sc = sc if sc > 0 else 1.0
                spr2 = spr if abs(sc - 1.0) < 1e-4 else self._scale_alpha(spr, sc, 1.0)
                frame.paste(spr2, (int(cx + dx - spr2.width / 2), int(cy + dy - spr2.height / 2 - lift * 6 * u)), spr2)
                continue
            p = clamp((t - start) / 0.15)
            a = min(1.0, p * 2)
            spr2 = spr if a >= 1 else self._fade(spr, a)
            frame.paste(spr2, (int(cx + dx - spr2.width / 2), int(cy + dy - spr2.height / 2 + (1 - ease_out(p)) * 8 * u)), spr2)
        # chips
        chip = self._visible(self.chips, t)
        if chip is not None:
            spr, pad = self.chip_sprite(chip)
            p = clamp((t - chip["start"]) / 0.22)
            e = ease_out(p)
            a = min(1.0, p * 3)
            s = spr if (e >= 1 and a >= 1) else self._scale_alpha(spr, 1 + 0.18 * (1 - e), a)
            x = int(0.034 * W - (s.width - spr.width) / 2)
            y = int(0.056 * H - (s.height - spr.height) / 2)
            frame.paste(s, (x, y), s)
        # subtitle
        sub = self._visible(self.subs, t)
        if sub is not None:
            spr, pad = self.subtitle_sprite(sub["text"], sub.get("highlight"))
            p = clamp((t - sub["start"]) / 0.14)
            a = min(1.0, p * 2.5)
            spr2 = spr if a >= 1 else self._fade(spr, a)
            bottom = int(H * (0.055 if W >= H else 0.085))
            x = (W - spr2.width) // 2
            y = H - bottom - spr2.height + int((1 - ease_out(p)) * 10 * u)
            frame.paste(spr2, (x, y), spr2)

    @staticmethod
    def _fade(spr, a):
        out = spr.copy()
        out.putalpha(spr.split()[3].point(lambda v: int(v * a)))
        return out

    @staticmethod
    def _scale_alpha(spr, scale, a):
        w, h = max(1, int(spr.width * scale)), max(1, int(spr.height * scale))
        out = spr.resize((w, h), Image.Resampling.BILINEAR)
        if a < 1:
            out.putalpha(out.split()[3].point(lambda v: int(v * a)))
        return out

    def frame(self, t, single=False):
        f = self.shot_frame(t, single=single)
        self.overlay(f, t)
        return f

    def close(self):
        self._close_other_clips(None)


# ---------------- 字幕与清单 ----------------

def subs_from_manifest(manifest):
    """按语气段拆句、按字数分配时间，生成 subtitles 列表。"""
    out = []
    for s in manifest.get("sentences", []):
        text = s["text"].strip()
        start, end = float(s["start"]), float(s["end"])
        parts = [p.strip() for p in re.split(r"(?<=[。？！?!])", text) if p.strip()]
        pieces = []
        for p in parts:
            if len(p) > 26 and "，" in p:
                k = len(p) // 2
                idxs = [i for i, ch in enumerate(p) if ch == "，"]
                cut = min(idxs, key=lambda i: abs(i - k)) + 1
                pieces.extend([p[:cut].strip(), p[cut:].strip()])
            else:
                pieces.append(p)
        weights = [max(1, len(re.sub(r"[，。、；：！？,.;:!?\s]", "", p))) for p in pieces]
        total_w = sum(weights) or 1
        dur = max(0.8, end - start)
        cur = start
        for i, (p, w) in enumerate(zip(pieces, weights)):
            d = dur * w / total_w
            if i == len(pieces) - 1:
                nxt = end
            else:
                nxt = cur + d
            out.append({"start": round(cur, 3), "end": round(nxt, 3), "text": p})
            cur = nxt
    return out


def write_srt(subs, path):
    def ts(x):
        x = max(0.0, x)
        ms = int(round(x * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, s in enumerate(subs, 1):
        lines += [str(i), f"{ts(s['start'])} --> {ts(s['end'])}", s["text"], ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def audio_duration(path, ffmpeg):
    path = Path(path)
    if path.suffix.lower() == ".wav":
        try:
            import wave
            with wave.open(str(path)) as w:
                return w.getnframes() / float(w.getframerate())
        except Exception:
            pass
    probe = None
    cand = Path(ffmpeg).with_name("ffprobe")
    if cand.exists():
        probe = str(cand)
    elif shutil.which("ffprobe"):
        probe = shutil.which("ffprobe")
    if probe:
        try:
            out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                 capture_output=True, text=True).stdout.strip()
            if out:
                return float(out)
        except Exception:
            pass
    try:  # 最后兜底：解析 ffmpeg -i 的 Duration 行
        err = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
        m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return None


def parse_size(s):
    m = re.match(r"^(\d+)x(\d+)$", s.strip().lower())
    if not m:
        raise SystemExit(f"--size 格式应为 1920x1080：{s}")
    return int(m.group(1)), int(m.group(2))


# ---------------- 时间线校验 ----------------

def validate_timeline(tl, base, ffmpeg=None):
    """镜头必须从 0 开始、首尾相接、文件存在且能解码；否则明确报错，避免静默出黑帧/错位。"""
    shots = sorted(tl.get("shots", []) or [], key=lambda s: float(s.get("start", 0)))
    if not shots:
        raise SystemExit("timeline 校验不通过：shots 不能为空，至少要有一个镜头")
    problems = []
    for i, s in enumerate(shots, 1):
        if "start" not in s or "end" not in s or float(s["end"]) <= float(s["start"]):
            problems.append(f"镜{i} 起止时间不对：{s.get('start')}–{s.get('end')}")
        if ("image" in s) == ("clip" in s):
            problems.append(f"镜{i} 必须且只能写 image 或 clip 之一")
            continue
        rel = s.get("image") if "image" in s else s.get("clip")
        p = Path(str(rel))
        p = p if p.is_absolute() else Path(base) / p
        if not p.exists():
            problems.append(f"镜{i} 文件不存在：{p}")
            continue
        if "image" in s:
            try:
                with Image.open(p) as im:
                    im.verify()
            except Exception as e:  # noqa: BLE001
                problems.append(f"镜{i} 图片无法打开/已损坏：{p}（{type(e).__name__}: {e}）")
        elif ffmpeg:
            # 必须真的解出一帧视频画面：只有音轨的 MP4、坏 MP4 都会在这里被拦下
            try:
                r = subprocess.run([ffmpeg, "-v", "error", "-i", str(p), "-map", "0:v:0", "-an",
                                    "-frames:v", "1", "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                   capture_output=True, timeout=120)
                err = (r.stderr or b"").decode("utf-8", "replace").strip()
                if r.returncode != 0 or len(r.stdout or b"") < 64 * 36 * 3:
                    first = err.splitlines()[0] if err else f"退出码 {r.returncode}，没解出视频帧"
                    problems.append(f"镜{i} clip 无法解码（没有可用的视频画面）：{p}（{first}）")
            except Exception as e:  # noqa: BLE001
                problems.append(f"镜{i} clip 解码检查失败：{p}（{type(e).__name__}: {e}）")
    if abs(float(shots[0]["start"])) > 0.05:
        problems.append(f"第 1 镜从 {shots[0]['start']}s 开始：镜头必须从 0 开始")
    for a, b in zip(shots, shots[1:]):
        d = float(b["start"]) - float(a["end"])
        if abs(d) > 0.05:
            kind = "空隙" if d > 0 else "重叠"
            problems.append(f"镜间隙 {a['end']}s→{b['start']}s：{kind} {abs(d):.2f}s")
    if problems:
        raise SystemExit(
            "timeline 校验不通过：\n  - " + "\n  - ".join(problems)
            + "\n请让 shots 从 0 开始、首尾相接盖满全片，并确认每镜图片/clip 存在且能正常打开。")
    return shots


# ---------------- 主流程 ----------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="timeline.json → MP4（镜头 + 字幕 + 章节标 + 音轨）")
    ap.add_argument("--timeline", required=True, help="timeline.json 路径")
    ap.add_argument("--audio", default=None, help="音轨 wav/m4a（旁白或旁白+BGM，路径 C 可传 BGM）；不传则出无声片")
    ap.add_argument("--out", default=None, help="输出 mp4（--preview-at 模式下可省略）")
    ap.add_argument("--manifest", default=None, help="manifest.json；timeline 没写 subtitles 时用它自动生成字幕")
    ap.add_argument("--srt", default=None, help="同时导出的 SRT 字幕路径")
    ap.add_argument("--size", default=None, help="覆盖 timeline 的 size，如 1080x1920 或 960x540（草稿）/ 540x960（竖屏草稿）")
    ap.add_argument("--fps", type=int, default=None, help="覆盖 fps，默认 30")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preset", default="medium")
    ap.add_argument("--total", type=float, default=None,
                    help="总时长（秒）；默认取 min(音轨时长, 镜头结尾)，没有音轨取镜头结尾。试片/无声版显式传目标时长")
    ap.add_argument("--preview-at", default=None, help="只出静帧预览：逗号分隔的秒数，如 1.0,7.5")
    ap.add_argument("--preview-dir", default=None, help="预览静帧输出目录；默认 timeline 所在目录")
    ap.add_argument("--no-subtitles", action="store_true")
    ap.add_argument("--no-chips", action="store_true")
    ap.add_argument("--font", default=None, help="中文字体路径（默认自动找 Noto CJK / 冬青黑体 / 微软雅黑）")
    ap.add_argument("--font-index", type=int, default=None, help=".ttc 子字体编号；默认用内置候选表的编号")
    ap.add_argument("--ffmpeg", default=None)
    args = ap.parse_args(argv)

    tl_path = Path(args.timeline).expanduser().resolve()
    if not tl_path.exists():
        raise SystemExit(f"timeline 文件不存在：{tl_path}")
    try:
        tl = json.loads(tl_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"timeline.json 不是合法 JSON：{e}")
    base = tl_path.parent
    ffmpeg = find_ffmpeg(args.ffmpeg)

    if args.font:
        if not Path(args.font).exists():
            raise SystemExit(f"字体不存在：{args.font}")
        font_path, font_index = args.font, (args.font_index or 0)
    else:
        font_path, font_index = find_font()
        if args.font_index is not None:
            font_index = args.font_index

    W, H = parse_size(args.size) if args.size else tuple(tl.get("size", [1920, 1080]))
    fps = args.fps or int(tl.get("fps", 30))

    # 字幕来源：timeline 自带 > --manifest 自动生成；都没有就报错（路径 C 无声版必须把字幕写进 timeline）
    if args.no_subtitles:
        tl["subtitles"] = []
    elif not tl.get("subtitles"):
        if not args.manifest:
            raise SystemExit(
                "timeline 没有 subtitles，也没传 --manifest：\n"
                "  - 有旁白：加 --manifest 02-旁白/manifest.json（按语气段自动拆句）；\n"
                "  - 路径 C 无声版：把每条字幕 {start,end,text} 直接写进 timeline.json 的 subtitles；\n"
                "  - 确认不要字幕：加 --no-subtitles。")
        mp = Path(args.manifest).expanduser()
        if not mp.exists():
            raise SystemExit(f"manifest 文件不存在：{mp}（路径 C 无声版没有 manifest，请把字幕写进 timeline.json）")
        tl["subtitles"] = subs_from_manifest(json.loads(mp.read_text(encoding="utf-8")))
    elif args.manifest and not Path(args.manifest).expanduser().exists():
        print(f"提示：timeline 已有 subtitles，忽略不存在的 --manifest {args.manifest}")

    if args.no_chips:
        tl["chips"] = []

    shots = validate_timeline(tl, base, ffmpeg)
    shots_end = max(float(s["end"]) for s in shots)

    audio_path = None
    audio_dur = None
    if args.audio:
        audio_path = Path(args.audio).expanduser()
        if not audio_path.exists():
            raise SystemExit(f"音轨文件不存在：{audio_path}")
        audio_dur = audio_duration(str(audio_path), ffmpeg)
        if not audio_dur:
            raise SystemExit(f"读不出音轨时长（文件损坏或不是音频）：{audio_path}")

    if args.total is not None:
        total = float(args.total)
        if total <= 0:
            raise SystemExit("--total 必须大于 0")
        if total > shots_end + 0.05:
            raise SystemExit(f"--total {total:.2f}s 超过镜头结尾 {shots_end:.2f}s：镜头没盖满全片，请补镜头或改 --total")
    elif audio_dur is not None:
        total = min(audio_dur, shots_end)
        if shots_end < audio_dur - 0.05:
            print(f"提示：镜头只到 {shots_end:.2f}s，音轨 {audio_dur:.2f}s → 按镜头结尾输出 {total:.2f}s"
                  f"（试片/截断；整片请让镜头盖满音轨，或用 --total 明确指定）")
        elif audio_dur < shots_end - 0.05:
            print(f"提示：音轨 {audio_dur:.2f}s 短于镜头结尾 {shots_end:.2f}s → 按音轨时长输出 {total:.2f}s")
    else:
        total = shots_end
    if audio_dur is not None and audio_dur < total - 0.05:
        raise SystemExit(f"音轨只有 {audio_dur:.2f}s，短于总时长 {total:.2f}s：片尾会静音，请缩短 --total 或换更长的音轨")
    if audio_dur is not None and audio_dur > total + 0.05:
        print(f"提示：音轨 {audio_dur:.2f}s 长于成片 {total:.2f}s，超出部分截断")

    r = Renderer(tl, base, W, H, fps, font_path, font_index, ffmpeg)
    subs = r.subs
    late = [s for s in subs if float(s.get("start", 0)) >= total - 0.05 or float(s.get("end", 0)) > total + 0.05]
    if late:
        print(f"提示：{len(late)} 条字幕超出总时长 {total:.2f}s，超出部分不会显示，SRT 里也会裁掉/截断")
    if args.srt:
        srt_subs = []
        for s in subs:
            if float(s.get("start", 0)) >= total - 0.05:
                continue
            c = dict(s)
            c["end"] = round(min(float(s["end"]), total), 3)
            if c["end"] - float(c["start"]) > 0.05:
                srt_subs.append(c)
        write_srt(srt_subs, args.srt)
        print(f"字幕：{args.srt}（{len(srt_subs)} 条，已按成片时长 {total:.2f}s 裁切）")

    if not args.preview_at and not args.out:
        raise SystemExit("缺 --out（成片输出路径）；只出静帧预览请用 --preview-at")

    if args.preview_at:
        out_dir = Path(args.preview_dir).expanduser() if args.preview_dir else base
        out_dir.mkdir(parents=True, exist_ok=True)
        for tok in args.preview_at.split(","):
            t = float(tok)
            im = r.frame(t, single=True)
            p = out_dir / f"预览-{t:g}s.jpg"
            im.save(p, quality=88)
            print(f"预览帧 {t:g}s → {p}")
        r.close()
        return

    n_frames = int(round(total * fps))
    print(f"渲染：{W}x{H} @ {fps}fps，{total:.2f}s（{n_frames} 帧）｜风格 {r.style}｜镜头 {len(r.shots)}｜字幕 {len(subs)}｜章节标 {len(r.chips)}")

    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    if audio_path is not None:
        cmd += ["-i", str(audio_path)]
    cmd += ["-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p"]
    if audio_path is not None:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    cmd += ["-t", f"{total:.3f}", "-movflags", "+faststart", str(out)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    failed = False
    try:
        for i in range(n_frames):
            t = i / fps
            im = r.frame(t)
            enc.stdin.write(im.tobytes())
            if i % max(1, fps * 10) == 0:
                print(f"  {t:5.1f}s / {total:.1f}s", flush=True)
    except BaseException:
        failed = True
        raise
    finally:
        enc.stdin.close()
        rc = enc.wait()
        r.close()
        if failed or rc != 0:
            # 中途失败不留半截成片，避免被当成成品交付
            try:
                out.unlink()
            except OSError:
                pass
    if rc != 0:
        raise SystemExit(f"ffmpeg 编码失败（退出码 {rc}）")
    print(f"完成：{out}（{total:.2f}s，{'音轨：' + str(audio_path) if audio_path else '无音轨'}）")


if __name__ == "__main__":
    main()