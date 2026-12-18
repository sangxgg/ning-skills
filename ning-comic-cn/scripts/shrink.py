#!/usr/bin/env python3
"""把一页原图缩到适合模型读图的尺寸（替代 macOS 专属的 sips，跨平台）。

用法:
    python3 shrink.py <原页.jpg> [最长边=1900] [输出.jpg]

输出默认写到系统临时目录：<原文件名>_small.jpg；打印实际路径。
"""
import os
import sys
import tempfile

from PIL import Image


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = sys.argv[1]
    maxdim = int(sys.argv[2]) if len(sys.argv) > 2 else 1900
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(
        tempfile.gettempdir(), os.path.splitext(os.path.basename(src))[0] + '_small.jpg')
    im = Image.open(src).convert('RGB')
    w, h = im.size
    scale = min(1.0, maxdim / max(w, h))
    if scale < 1.0:
        im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    im.save(out, quality=78)
    print(f'saved {out} {im.size[0]}x{im.size[1]} ({os.path.getsize(out) // 1024} KB)')


if __name__ == '__main__':
    main()