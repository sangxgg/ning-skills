#!/usr/bin/env python3
"""检查解出来的漫画页是否符合处理要求（准入检查，只读）。

用法:
    python3 inspect_material.py "<页面目录>" [--sheet 联系表输出.jpg] [--min-width 1200]

输出:
  1) 页数、主流尺寸、尺寸最小的几页
  2) 异常页清单：低清页（宽 < min-width 或明显小于主流宽）、疑似双页跨页（横图）、
     近乎空白页（纯白/纯黑/纯色）、尺寸明显不同的页
  3) 可选：把所有页缩略成一张联系表（--sheet），供人工/模型目检：
     文字是否清晰、是否为目标语言、页序是否连续、有无水印遮挡

脚本只能查“机器能看出来的”问题；文字是否清晰可读、内容是否马赛克/糊，要用 --sheet 或
shrink.py 抽读 1–3 页人工确认。
"""
import os
import sys

from PIL import Image

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff')


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = os.path.abspath(args[0])
    sheet = None
    if '--sheet' in sys.argv:
        sheet = sys.argv[sys.argv.index('--sheet') + 1]
    min_w = 1200
    if '--min-width' in sys.argv:
        min_w = int(sys.argv[sys.argv.index('--min-width') + 1])

    files = sorted([f for f in os.listdir(folder) if f.lower().endswith(IMG_EXT)],
                   key=lambda s: (len(s), s))
    if not files:
        raise SystemExit(f'目录里没有图片: {folder}')

    rows = []
    for f in files:
        p = os.path.join(folder, f)
        try:
            im = Image.open(p)
            w, h = im.size
            th = im.convert('L')
            th.thumbnail((160, 160))
            px = th.tobytes()
            n = len(px)
            mean = sum(px) / n
            var = sum((v - mean) ** 2 for v in px) / n
            std = var ** 0.5
            rows.append({'f': f, 'w': w, 'h': h, 'kb': os.path.getsize(p) // 1024,
                         'mean': mean, 'std': std})
        except Exception as e:  # noqa: BLE001
            rows.append({'f': f, 'err': str(e)})

    ok = [r for r in rows if 'w' in r]
    print(f'页面目录: {folder}')
    print(f'页数: {len(rows)}（可读取 {len(ok)}）')
    if ok:
        ws = sorted(r['w'] for r in ok)
        hs = sorted(r['h'] for r in ok)
        mw = ws[len(ws) // 2]
        mh = hs[len(hs) // 2]
        print(f'主流尺寸（中位）: {mw}x{mh}；宽范围 {ws[0]}–{ws[-1]}，高范围 {hs[0]}–{hs[-1]}')

        lowres = [r for r in ok if r['w'] < min_w or r['w'] < 0.6 * mw]
        spreads = [r for r in ok if r['w'] / r['h'] > 1.05]
        blanks = [r for r in ok if r['std'] < 8 or r['mean'] > 250]
        small_files = [r for r in ok if r['kb'] < 40]
        odd = [r for r in ok if abs(r['w'] - mw) > 0.25 * mw]

        def show(title, items, fmt):
            print(f'{title}: ' + ('无' if not items else ''))
            for r in items[:12]:
                print('  - ' + fmt(r))
            if len(items) > 12:
                print(f'  … 共 {len(items)} 页')

        show('低清页（宽 < %d 或不足主流宽 60%%）' % min_w, lowres,
             lambda r: f"{r['f']}  {r['w']}x{r['h']}  {r['kb']}KB")
        show('疑似双页跨页（横图）', spreads, lambda r: f"{r['f']}  {r['w']}x{r['h']}（按单页处理，字号可放大）")
        show('近乎空白页（纯白/纯黑/纯色）', blanks, lambda r: f"{r['f']}  mean={r['mean']:.0f} std={r['std']:.1f}")
        show('体积偏小页（<40KB，可能细节少）', small_files, lambda r: f"{r['f']}  {r['kb']}KB")
        show('尺寸明显不同的页', odd, lambda r: f"{r['f']}  {r['w']}x{r['h']}")
        if not (lowres or spreads or blanks or odd):
            print('机器检查: 未发现低清/跨页/空白/尺寸异常')

    if sheet:
        cols = 6
        thw = 220
        cells = []
        for i, r in enumerate(ok, 1):
            im = Image.open(os.path.join(folder, r['f'])).convert('RGB')
            im.thumbnail((thw, 340))
            cells.append((i, im))
        if cells:
            ch = max(im.size[1] for _, im in cells) + 18
            cw = thw + 10
            nrows = (len(cells) + cols - 1) // cols
            canvas = Image.new('RGB', (cols * cw, nrows * ch), (245, 245, 245))
            from PIL import ImageDraw
            dr = ImageDraw.Draw(canvas)
            for idx, (i, im) in enumerate(cells):
                cx = (idx % cols) * cw + 5
                cy = (idx // cols) * ch + 14
                canvas.paste(im, (cx, cy))
                dr.text((cx, cy - 12), f'p{i:03d}', fill=(20, 20, 20))
            canvas.save(sheet, quality=85)
            print('联系表已保存:', sheet, canvas.size, '（打开目检：文字清晰度/语言/页序/水印）')


if __name__ == '__main__':
    main()