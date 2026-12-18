#!/usr/bin/env python3
"""检查运行本 skill 所需的环境，报告哪些能力可用、缺什么。

用法:
    python3 check_env.py

检查项:
  1) Python 与 Pillow（出图必需）
  2) 中文字体（出图必需）
  3) 解包工具 bsdtar / unzip / 7z / unrar（解 CBR/CBZ 等）
  4) PDF 渲染：PyMuPDF 或 pdftoppm（输入 PDF 时需要）

退出码 0 = 出图核心能力就绪；1 = 有阻断项（缺 Pillow 或中文字体）。
"""
import os
import platform
import shutil
import sys

FONT_CANDIDATES = [
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    '/System/Library/Fonts/PingFang.ttc',
    '/Library/Fonts/Arial Unicode.ttf',
    'C:/Windows/Fonts/msyh.ttc',
    'C:/Windows/Fonts/simhei.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    '/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc',
]


def main():
    print(f'OS: {platform.system()} {platform.release()} ({platform.machine()})')
    print(f'Python: {sys.version.split()[0]}  {sys.executable}')

    ok_pil = False
    try:
        import PIL
        from PIL import Image, ImageDraw, ImageFont  # noqa: F401
        print(f'Pillow: {PIL.__version__}  OK')
        ok_pil = True
    except Exception as e:  # noqa: BLE001
        print(f'Pillow: 未安装（{e}）')

    fonts = [f for f in FONT_CANDIDATES if os.path.exists(f)]
    if fonts:
        print('中文字体: ' + ' | '.join(fonts))
    else:
        print('中文字体: 未找到（可在页面配置里用 "font": "字体绝对路径" 指定）')

    tools = {}
    for t in ('bsdtar', 'unzip', '7z', '7zz', 'unrar', 'pdftoppm'):
        tools[t] = shutil.which(t)
    print('解包/转换工具: ' + ', '.join(f'{k}={v or "缺失"}' for k, v in tools.items()))

    pdf = []
    for mod in ('fitz', 'pymupdf'):
        try:
            __import__(mod)
            pdf.append(f'Python 模块 {mod} OK')
            break
        except Exception:  # noqa: BLE001
            pass
    if tools.get('pdftoppm'):
        pdf.append('pdftoppm OK')
    print('PDF 渲染: ' + ('；'.join(pdf) if pdf else '不可用（输入 PDF 需安装 PyMuPDF 或 poppler）'))

    zip_ok = tools.get('bsdtar') or tools.get('unzip')
    rar_ok = tools.get('bsdtar') or tools.get('7z') or tools.get('7zz') or tools.get('unrar')
    print('能力小结:')
    print(f'  - 输出标注页（Pillow+字体）: {"可用" if ok_pil and fonts else "不可用"}')
    print(f'  - CBZ/ZIP 素材: {"可用" if zip_ok else "需安装 bsdtar 或 unzip"}')
    print(f'  - CBR/RAR/7z 素材: {"可用" if rar_ok else "需安装 bsdtar / libarchive 或 7zip"}')
    print(f'  - PDF 素材: {"可用" if pdf else "需安装 PyMuPDF 或 poppler"}')
    sys.exit(0 if ok_pil and fonts else 1)


if __name__ == '__main__':
    main()