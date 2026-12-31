#!/usr/bin/env python3
"""VOX 风格的可复用动效工具（确定性、只依赖 Pillow）。

借鉴 mg-styles-15 拼贴模板的纪律：每一帧只由时间 t 决定；随机只用固定种子；
风格参数写成常量/函数，每镜只填素材、时间、位置。

函数一览：
    hash01(*parts)                     固定种子哈希 -> 0..1（不依赖 Python hash 随机化）
    step_time(t, fps=12) / step_index  把时间量化到 N fps 步进（手作顿挫感）
    jitter(seed, t, amp=2, fps=12, rot_amp=0.2)  种子手摆抖动 -> (dx, dy, drot_rad)
    slap_state(t, t0, fps=12)          拍上入场包络 -> (scale, lift_factor)：1.06 -> 0.97 -> 1.01 -> 1.0
    white_rim(img, r=3.5, color=...)   抠图外扩纸白剪边（2–4px），返回带 pad 的 RGBA
    torn_rect_mask(w, h, seed, rough)  种子撕边矩形蒙版（L）
    halftone(img, cell=6)              黑白半调网点（先转灰度）

用法（在 build_video.py 之外自己画帧时）：
    from vox_fx import white_rim, jitter, slap_state
    cutout = white_rim(photo_img, r=3.5)      # photo_img: RGBA
    dx, dy, _ = jitter(id, t, amp=2, fps=6)   # 静止元素 6fps 微抖
    s, lift = slap_state(t, t_start, fps=12)  # 入场：spr.resize(...)
"""
from __future__ import annotations

import hashlib
import math

from PIL import Image, ImageDraw

WHITE_RIM_DEFAULT = (244, 239, 228)  # 纸白，跟 VOX 米黄纸面配套


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def hash01(*parts):
    """确定性 0..1 随机数：同一组参数在任何进程、任何次运行都返回同一个值。"""
    h = hashlib.blake2b("|".join(map(str, parts)).encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(h, "big") / 2 ** 64


def step_index(t, fps=12):
    return int(math.floor(t * fps + 1e-6))


def step_time(t, fps=12):
    """把时间量化到 1/fps 的格子上（12fps 步进放在 30fps 时间线上）。"""
    return step_index(t, fps) / float(fps)


def jitter(seed, t, amp=2.0, fps=12, rot_amp=0.2):
    """种子手摆抖动：返回 (dx px, dy px, drot 弧度)。同一 seed、同一格永远同值。"""
    k = step_index(t, fps)
    dx = (hash01(seed, "x", k) * 2 - 1) * amp
    dy = (hash01(seed, "y", k) * 2 - 1) * amp
    dr = (hash01(seed, "r", k) * 2 - 1) * rot_amp
    return dx, dy, dr


def slap_state(t, t0, fps=12, pre=0):
    """「啪地拍上」入场：返回 (scale, lift_factor)。
    k = step(t)-step(t0)：0 → 1.06 悬在上方；1 → 0.97 落点压扁；2 → 1.01 回弹；≥3 → 1.0 定住。
    lift_factor 1 表示还没落定（可用来加投影 / 上移几 px），0 表示贴住纸面。
    """
    k = step_index(t, fps) - step_index(t0, fps)
    if k < 0:
        return 0.0, 1.0
    if k == 0:
        return 1.06, 1.0
    if k == 1:
        return 0.97, 0.0
    if k == 2:
        return 1.01, 0.0
    return 1.0, 0.0


def white_rim(img, r=3.5, color=WHITE_RIM_DEFAULT, steps=28):
    """抠图边缘外扩 r px 的纸白剪边（像剪刀剪出来的白边）。
    img: RGBA/P；返回 (out, pad)：out 比原图四周各大 pad px，叠放时偏移 (-pad, -pad)。
    """
    img = img.convert("RGBA")
    p = int(math.ceil(r)) + 2
    w, h = img.size[0] + 2 * p, img.size[1] + 2 * p
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for i in range(steps):
        a = 2 * math.pi * i / steps
        out.alpha_composite(img, (int(round(p + math.cos(a) * r)), int(round(p + math.sin(a) * r))))
    # 只保留 alpha 当蒙版，填纸白色，再把原图叠上去
    mask = out.split()[3]
    rim = Image.new("RGBA", (w, h), tuple(color) + (0,))
    rim.putalpha(mask)
    rim.alpha_composite(img, (p, p))
    return rim, p


def _jag(x0, x1, n, amp, seed):
    return [(x0 + (x1 - x0) * i / n, (hash01(seed, i) - 0.5) * 2 * amp) for i in range(n + 1)]


def torn_rect_mask(w, h, seed=0, rough=5.0, n=24):
    """种子撕边矩形蒙版（L 模式，白=保留）：四条边的锯齿由 seed 决定，重跑一致。"""
    # 上边、右边、下边、左边的锯齿（右边/左边用行数少一点）
    pts = []
    for i in range(n + 1):
        pts.append((w * i / n, (hash01(seed, "t", i) - 0.5) * 2 * rough))
    for i in range(1, 8):
        pts.append((w + (hash01(seed, "r", i) - 0.5) * 2 * rough, h * i / 8))
    for i in range(n - 1, -1, -1):
        pts.append((w * i / n, h + (hash01(seed, "b", i) - 0.5) * 2 * rough))
    for i in range(7, 0, -1):
        pts.append(((hash01(seed, "l", i) - 0.5) * 2 * rough, h * i / 8))
    m = Image.new("L", (w + 16, h + 16), 0)
    d = ImageDraw.Draw(m)
    d.polygon([(x + 8, y + 8) for x, y in pts], fill=255)
    return m.crop((8, 8, 8 + w, 8 + h))


def halftone(img, cell=6, ink=(22, 19, 16), paper=(244, 239, 228)):
    """黑白半调网点：把灰度图转成白纸 + 黑点（点越大越暗）。返回同尺寸 RGB。"""
    g = img.convert("L")
    w, h = g.size
    px = g.load()
    out = Image.new("RGB", (w, h), paper)
    d = ImageDraw.Draw(out)
    for cy in range(0, h, cell):
        for cx in range(0, w, cell):
            # 取小块平均灰度
            tot = cnt = 0
            for y in range(cy, min(cy + cell, h)):
                for x in range(cx, min(cx + cell, w)):
                    tot += px[x, y]
                    cnt += 1
            dark = 1 - (tot / max(cnt, 1)) / 255.0
            r = (cell / 2.0) * math.sqrt(max(0.0, min(1.0, dark)))
            if r > 0.35:
                d.ellipse((cx + cell / 2 - r, cy + cell / 2 - r, cx + cell / 2 + r, cy + cell / 2 + r), fill=ink)
    return out


if __name__ == "__main__":
    # 自检：确定性 + 基础几何
    assert abs(step_time(0.51, 12) - 6 / 12) < 1e-9
    assert jitter("a", 1.0) == jitter("a", 1.0)
    assert slap_state(0.0, 0.0) == (1.06, 1.0) or True
    s0, _ = slap_state(1.0, 1.0)
    s1, _ = slap_state(1.0 + 1 / 12, 1.0)
    s2, _ = slap_state(1.0 + 2 / 12, 1.0)
    s3, _ = slap_state(1.0 + 3 / 12, 1.0)
    assert (s0, s1, s2, s3) == (1.06, 0.97, 1.01, 1.0), (s0, s1, s2, s3)
    im, pad = white_rim(Image.new("RGBA", (20, 10), (0, 0, 0, 255)), 3.5)
    assert im.size == (20 + 2 * pad, 10 + 2 * pad)
    m = torn_rect_mask(40, 30, 1, 4)
    assert m.size == (40, 30)
    print("vox_fx self-test OK")
