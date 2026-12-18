#!/usr/bin/env python3
"""裁出漫画页的一块区域并叠加 50px 坐标网格，用来量气泡 / 标签 / 注释框的坐标。

用法:
    python3 grid_crop.py <原页.jpg> <x0> <y0> <x1> <y1> [输出.jpg] [--step 50]
例:
    python3 grid_crop.py p003.jpg 370 880 770 1250 g2.jpg
"""
import os
import sys
import tempfile

from PIL import Image, ImageDraw


def main():
    if len(sys.argv) < 6:
        print(__doc__)
        sys.exit(1)
    src = sys.argv[1]
    x0, y0, x1, y1 = map(int, sys.argv[2:6])
    out = sys.argv[6] if len(sys.argv) > 6 and not sys.argv[6].startswith('--') else os.path.join(tempfile.gettempdir(), 'grid.jpg')
    step = 50
    if '--step' in sys.argv:
        step = int(sys.argv[sys.argv.index('--step') + 1])

    im = Image.open(src).convert('RGB')
    cr = im.crop((x0, y0, x1, y1))
    dr = ImageDraw.Draw(cr)
    for x in range(x0 - x0 % step + step, x1, step):
        dr.line([(x - x0, 0), (x - x0, y1 - y0)], fill=(0, 200, 0), width=1)
        dr.text((x - x0 + 2, 2), str(x), fill=(0, 120, 0))
    for y in range(y0 - y0 % step + step, y1, step):
        dr.line([(0, y - y0), (x1 - x0, y - y0)], fill=(0, 200, 0), width=1)
        dr.text((2, y - y0 + 2), str(y), fill=(0, 120, 0))
    cr.save(out, quality=85)
    print('saved', out, cr.size)


if __name__ == '__main__':
    main()