#!/usr/bin/env python3
"""漫画中文标注页生成器（配置驱动）：把英文漫画的一页做成「气泡内中文 + 旁白标签 + 空白处注释」。

用法:
    python3 make_page.py configs/p000_03.json
    python3 make_page.py configs/p000_03.json --preview   # 额外输出 1/2 缩略预览

配置文件（JSON）字段:
{
  "src":  "原图路径.jpg",              # 必填，原始页面（原画质，1988x3056 或翻倍页 3975x3056）
  "out":  "输出路径.jpg",              # 必填
  "groups": [                          # 必填：需要涂白的气泡群（每个群=一个连通的白色区域）
    {"crop": [x0,y0,x1,y1],            #   群的裁剪框（把该群完整圈住，留 20~30px 余量）
     "seeds": [[x,y], ...]}            #   落在该群气泡内的候选点（程序自动吸附到最近白色像素，取最大的连通块）
  ],
  "bubbles": [                         # 必填：每个气泡里要放的中文
    {"rough": [x0,y0,x1,y1],           #   该气泡的大致外框（在涂白区域范围内）
     "text": "中文译文",
     "start": 34,                      #   起始字号（自动缩小直到放得下）
     "single": false}                  #   可选：true=强制排成一行（用于很短的句子）
  ],
  "labels": [                          # 可选：气泡之外的旁白/字幕/画面文字（小标签，白底红框）
    {"x": 70, "y": 222, "text": "巴克斯特大厦。", "maxw": 520, "fs": 30}
  ],
  "notes": [                           # 可选：页面空白处的背景/人物注释（米色底蓝框）
    {"box": [40,14,840,118], "title": "【背景】", "body": "...", "fs": 20}
  ]
}

可选字段: "font": "某个中文字体路径"（不填则自动在常见位置找一个，优先 冬青黑体/微软雅黑/Noto CJK）。
依赖: Python 3 + Pillow（不要动系统 Python）。
"""
import json
import sys
from collections import deque

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    '/System/Library/Fonts/Hiragino Sans GB.ttc',        # macOS 冬青黑体
    '/System/Library/Fonts/PingFang.ttc',                # macOS 苹方
    '/Library/Fonts/Arial Unicode.ttf',
    'C:/Windows/Fonts/msyh.ttc',                         # Windows 微软雅黑
    'C:/Windows/Fonts/simhei.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
]
FP = None    # 运行时确定（见 resolve_font）
CLOSE = '，。！？；：、”』」）…'
WHITENED = (250, 250, 248)   # 涂白后用来识别气泡区域的专用色（不要与原图纯白 255 混淆）


def resolve_font(cfg):
    global FP
    import os
    cand = [cfg.get('font')] if cfg.get('font') else []
    cand += FONT_CANDIDATES
    for f in cand:
        if f and os.path.exists(f):
            FP = f
            return f
    raise SystemExit('找不到可用的中文字体，请在配置里加 "font": "字体绝对路径"')


# ---------------- 工具函数 ----------------
def snap(mask, sx, sy, cw, ch, rad=90):
    """把种子点吸附到最近的白色像素"""
    if 0 <= sx < cw and 0 <= sy < ch and mask[sy][sx]:
        return sx, sy
    for r in range(1, rad):
        for dx in range(-r, r + 1):
            for dy in (-r, r):
                nx, ny = sx + dx, sy + dy
                if 0 <= nx < cw and 0 <= ny < ch and mask[ny][nx]:
                    return nx, ny
    return None


def whiten_group(im, crop, seeds, thr=185):
    """把 crop 内与种子连通的白色区域（含气泡内的洞=文字）整块涂成 WHITENED 色。
    这样气泡里的英文被清掉，气泡形状（含尾巴）保持原样，不伤画格线条。"""
    px = im.load()
    x0, y0, x1, y1 = crop
    cw, ch = x1 - x0, y1 - y0
    mask = [[min(px[x0 + x, y0 + y]) > thr for x in range(cw)] for y in range(ch)]
    best = None
    for sx0, sy0 in seeds:
        s = snap(mask, sx0 - x0, sy0 - y0, cw, ch)
        if s is None:
            continue
        sx, sy = s
        reg = [[False] * cw for _ in range(ch)]
        q = deque([(sx, sy)])
        reg[sy][sx] = True
        cnt = 0
        while q:
            x, y = q.popleft()
            cnt += 1
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < cw and 0 <= ny < ch and mask[ny][nx] and not reg[ny][nx]:
                    reg[ny][nx] = True
                    q.append((nx, ny))
        if best is None or cnt > best[1]:
            best = (reg, cnt)
    if best is None:
        print('  [warn] group 没找到白色种子:', crop, seeds)
        return
    reg = best[0]
    # 填洞：从裁剪框四边在 ~reg 上 flood 得到“外部”，其余都算气泡内部
    outside = [[False] * cw for _ in range(ch)]
    q = deque()
    for x in range(cw):
        for y in (0, ch - 1):
            if not reg[y][x] and not outside[y][x]:
                outside[y][x] = True
                q.append((x, y))
    for y in range(ch):
        for x in (0, cw - 1):
            if not reg[y][x] and not outside[y][x]:
                outside[y][x] = True
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < cw and 0 <= ny < ch and not reg[ny][nx] and not outside[ny][nx]:
                outside[ny][nx] = True
                q.append((nx, ny))
    for y in range(ch):
        for x in range(cw):
            if reg[y][x] or not outside[y][x]:
                px[x0 + x, y0 + y] = WHITENED


def row_profile(im, rough):
    """统计 rough 内涂白区域每一行的左右边界（得到气泡真实轮廓的“行宽分布”）"""
    px = im.load()
    x0, y0, x1, y1 = rough
    prof = {}
    for y in range(y0, y1):
        xs = [x for x in range(x0, x1) if px[x, y] == WHITENED]
        if xs:
            prof[y] = (min(xs), max(xs))
    if not prof:
        return {}
    maxw = max(r - l for l, r in prof.values())
    # 去掉尾巴/边缘细条：只保留宽度 ≥ 45% 最大宽度的行
    return {y: v for y, v in prof.items() if v[1] - v[0] >= 0.45 * maxw}


def tokenize(text):
    """换行单位：单个字；“引号内容”整体；连续 ……/—— 整体（不拆）"""
    toks = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '“':
            j = text.find('”', i)
            if j == -1:
                toks.append(text[i:])
                break
            toks.append(text[i:j + 1])
            i = j + 1
            continue
        if ch in '…—':
            j = i
            while j < len(text) and text[j] == ch:
                j += 1
            toks.append(text[i:j])
            i = j
            continue
        toks.append(ch)
        i += 1
    return toks


def has_word(s):
    return any('\u4e00' <= ch <= '\u9fff' or ch.isalnum() for ch in s)


def wrap_by_avail(d, text, font, avails, shrink=0.94):
    """按“每行可用宽度表”贪心换行；行首禁则：收尾标点跟着上一行"""
    toks = tokenize(text)
    lines = []
    cur = ''
    for tk in toks:
        limit = avails[min(len(lines), len(avails) - 1)] * shrink
        if d.textlength(cur + tk, font=font) <= limit:
            cur += tk
        else:
            if cur and tk[0] in CLOSE:
                cur += tk
            else:
                if cur:
                    lines.append(cur)
                cur = tk
    if cur:
        lines.append(cur)
    return lines


def layout_bubble(d, text, prof, start, minf=13, force_single=False):
    """为气泡里的文字选字号与换行：逐字号尝试，要求每行宽度 ≤ 该行所处的气泡轮廓宽度"""
    ys = sorted(prof.keys())
    ytop, ybot = ys[0], ys[-1]
    cx = (min(prof[y][0] for y in ys) + max(prof[y][1] for y in ys)) / 2
    maxw = max(prof[y][1] - prof[y][0] for y in ys)
    if force_single:
        for fs in range(start, minf - 1, -1):
            font = ImageFont.truetype(FP, fs, index=0)
            if d.textlength(text, font=font) <= maxw * 0.88:
                lh = int(fs * 1.28)
                return font, [text], lh, cx, (ytop + ybot) / 2 - lh / 2
    font = ImageFont.truetype(FP, start, index=0)
    lines, lh, top = [text], int(start * 1.28), ytop
    for fs in range(start, minf - 1, -1):
        font = ImageFont.truetype(FP, fs, index=0)
        lh = int(fs * 1.28)
        for nlines in range(1, 10):
            total = lh * nlines
            if total > ybot - ytop:
                break
            top = (ytop + ybot) / 2 - total / 2
            avails = []
            for i in range(nlines):
                a, b = int(top + i * lh), int(top + (i + 1) * lh) - 1
                rows = [prof[y] for y in range(a, b + 1) if y in prof]
                avails.append(min(r - l for l, r in rows) if rows else 0)
            if any(a <= 0 for a in avails):
                continue
            lines = wrap_by_avail(d, text, font, avails)
            if len(lines) <= nlines and has_word(lines[-1]):
                if max(d.textlength(l, font=font) for l in lines) <= max(avails) * 0.97:
                    return font, lines, lh, cx, top
    return font, lines, lh, cx, top


def draw_label(d, x, y, text, maxw, fs=30):
    """旁白/画面文字小标签：白底、红框、圆角"""
    font = ImageFont.truetype(FP, fs, index=0)
    lines = []
    cur = ''
    for ch in text:
        if d.textlength(cur + ch, font=font) <= maxw:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    lh = int(fs * 1.3)
    tw = max(d.textlength(l, font=font) for l in lines)
    d.rounded_rectangle((x, y, x + tw + 20, y + lh * len(lines) + 12), radius=8,
                        fill=(255, 255, 255, 235), outline=(190, 30, 30, 255), width=4)
    for i, l in enumerate(lines):
        d.text((x + 10, y + 6 + i * lh), l, font=font, fill=(10, 10, 10))


def draw_note(d, box, title, body, fs=20):
    """空白处注释框：米色底、蓝框、红色标签头"""
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=12, fill=(255, 253, 240, 242),
                        outline=(45, 65, 120, 255), width=3)
    font = ImageFont.truetype(FP, fs, index=0)
    tfont = ImageFont.truetype(FP, fs + 2, index=0)
    lh = int(fs * 1.32)
    tw = d.textlength(title, font=tfont)
    d.text((x0 + 12, y0 + 9), title, font=tfont, fill=(150, 30, 30))
    toks = list(body)
    lines = []
    cur = ''
    first = True
    i = 0
    while i < len(toks):
        avail = (x1 - x0) - 24 - tw if first else (x1 - x0) - 24
        if d.textlength(cur + toks[i], font=font) <= avail:
            cur += toks[i]
            i += 1
        else:
            if cur and toks[i] in CLOSE and d.textlength(cur + toks[i], font=font) <= avail + fs:
                cur += toks[i]
                i += 1
                continue
            lines.append(cur)
            cur = ''
            first = False
    if cur:
        lines.append(cur)
    cy = y0 + 9
    for k, l in enumerate(lines):
        d.text((x0 + 12 + (tw if k == 0 else 0), cy), l, font=font, fill=(20, 20, 20))
        cy += lh
    if cy > y1:
        print(f'  [warn] 注释框溢出 {box}，文字底部到 y={cy}（考虑删字或调大框/调小 fs）')


# ---------------- 主流程 ----------------
def run(cfg_path, preview=False):
    import os
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    print('font:', resolve_font(cfg))
    base = os.path.dirname(os.path.abspath(cfg_path))
    for k in ('src', 'out'):
        if not os.path.isabs(cfg[k]):
            cfg[k] = os.path.normpath(os.path.join(base, cfg[k]))
    im = Image.open(cfg['src']).convert('RGB')
    print('page', im.size, 'from', cfg['src'])

    for g in cfg.get('groups', []):
        whiten_group(im, g['crop'], g['seeds'])

    d = ImageDraw.Draw(im)

    for b in cfg.get('bubbles', []):
        prof = row_profile(im, b['rough'])
        if not prof:
            print('  [warn] bubble rough 里没有涂白区域:', b['rough'], b['text'][:10])
            continue
        font, lines, lh, cx, top = layout_bubble(
            d, b['text'], prof, b.get('start', 34), force_single=b.get('single', False))
        for i, l in enumerate(lines):
            w = d.textlength(l, font=font)
            d.text((cx - w / 2, top + i * lh - 2), l, font=font, fill=(12, 12, 12))
        print(f"  bubble {b['text'][:6]:8s} font={font.size} lines={len(lines)}")

    for lb in cfg.get('labels', []):
        draw_label(d, lb['x'], lb['y'], lb['text'], lb.get('maxw', 500), lb.get('fs', 30))

    for nt in cfg.get('notes', []):
        draw_note(d, nt['box'], nt['title'], nt['body'], nt.get('fs', 20))

    os.makedirs(os.path.dirname(cfg['out']), exist_ok=True)
    im.save(cfg['out'], quality=90)
    print('saved ->', cfg['out'])
    if preview:
        w, h = im.size
        im.resize((w // 2, h // 2)).save(cfg['out'].rsplit('.', 1)[0] + '_preview.jpg', quality=88)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    run(sys.argv[1], preview='--preview' in sys.argv)