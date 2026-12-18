#!/usr/bin/env python3
"""找出一页漫画里的纯白空白区，帮助决定注释框（notes）和标签（labels）能放在哪。

用法:
    python3 find_blank.py <原页.jpg>

输出:
  1) 整行/整列纯白（>55% 白）的区间
  2) 顶部、底部空白带的高度，以及带内被画面占用的列区间（这些列避开）
  3) 左侧、右侧空白列带的宽度，以及带内被占用的行区间
"""
import sys

from PIL import Image


def runs(vals):
    if not vals:
        return []
    out = []
    s = p = vals[0]
    for v in vals[1:]:
        if v == p + 1:
            p = v
        else:
            out.append((s, p))
            s = p = v
    out.append((s, p))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    im = Image.open(sys.argv[1]).convert('RGB')
    W, H = im.size
    px = im.load()

    def wh(x, y):
        r, g, b = px[x, y]
        return r > 240 and g > 240 and b > 240

    print(f'page {W}x{H}')
    white_rows = [y for y in range(H) if sum(wh(x, y) for x in range(0, W, 4)) > (W // 4) * 0.55]
    white_cols = [x for x in range(W) if sum(wh(x, y) for y in range(0, H, 4)) > (H // 4) * 0.55]
    rr = runs(white_rows)
    cc = runs(white_cols)
    print('white row runs:', rr)
    print('white col runs:', cc)

    # 顶部/底部白带
    if rr and rr[0][0] == 0:
        y1 = rr[0][1]
        blocked = [x for x in range(W) if any(not wh(x, y) for y in range(0, y1 + 1, 3))]
        print(f'顶部空白带 y=0..{y1} (高 {y1+1})，被占用的 x 区间:', runs(blocked))
    if rr and rr[-1][1] == H - 1:
        y0 = rr[-1][0]
        blocked = [x for x in range(W) if any(not wh(x, y) for y in range(y0, H, 3))]
        print(f'底部空白带 y={y0}..{H-1} (高 {H-y0})，被占用的 x 区间:', runs(blocked))
    # 左/右白列带
    if cc and cc[0][0] == 0:
        x1 = cc[0][1]
        blocked = [y for y in range(H) if any(not wh(x, y) for x in range(0, x1 + 1, 3))]
        print(f'左侧空白带 x=0..{x1} (宽 {x1+1})，被占用的 y 区间:', runs(blocked)[:12])
    if cc and cc[-1][1] == W - 1:
        x0 = cc[-1][0]
        blocked = [y for y in range(H) if any(not wh(x, y) for x in range(x0, W, 3))]
        print(f'右侧空白带 x={x0}..{W-1} (宽 {W-x0})，被占用的 y 区间:', runs(blocked)[:12])


if __name__ == '__main__':
    main()