#!/usr/bin/env python3
"""把漫画素材解成按页序编号的单页图片。

用法:
    python3 extract_pages.py "<素材路径>" "<输出目录>" [--dpi 150]

支持的素材格式:
    .cbz .zip        ZIP 打包（Python zipfile）
    .cbr .rar .cb7 .7z   RAR/7z 打包（bsdtar；或 7z / unrar）
    .pdf             PDF（PyMuPDF 或 pdftoppm 渲染）
    .epub            EPUB（按 spine 顺序取图；图片常为低清，不推荐）
    <目录>            文件夹里直接放着一堆图片

输出:
    p001.jpg, p002.jpg ...（页序 = 按文件名自然排序后的顺序；JPG 原样复制，PNG/WebP 等转 JPG）
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff')


def natkey(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def save_copy(src_path, dst_dir, seq):
    """把一张图保存为 p{seq:03d}.jpg：JPG 原样复制，其余格式用 Pillow 转 JPG。"""
    ext = os.path.splitext(src_path)[1].lower()
    out = os.path.join(dst_dir, f'p{seq:03d}.jpg')
    if ext in ('.jpg', '.jpeg'):
        shutil.copyfile(src_path, out)
        return out
    from PIL import Image
    im = Image.open(src_path)
    if im.mode in ('RGBA', 'LA', 'P'):
        bg = Image.new('RGB', im.size, (255, 255, 255))
        im = im.convert('RGBA')
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    im.save(out, quality=95)
    return out


def natural_order(files):
    return sorted(files, key=lambda p: natkey(os.path.basename(p)))


def extract_zip(path, tmp):
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith('/') or '__MACOSX' in n:
                continue
            z.extract(n, tmp)
    return 'zip'


def extract_with_tool(path, tmp):
    for cmd in (['bsdtar', '-xf', path, '-C', tmp], ['7z', 'x', '-y', f'-o{tmp}', path],
                ['7zz', 'x', '-y', f'-o{tmp}', path], ['unrar', 'x', '-y', path, tmp + '/']):
        if shutil.which(cmd[0]):
            r = subprocess.run(cmd, capture_output=True)
            if r.returncode == 0:
                return cmd[0]
    raise SystemExit('解包失败：没找到可用的 bsdtar / 7z / unrar。请先安装再重试（见 references/environment.md）。')


def extract_epub(path, tmp):
    """按 OPF spine 顺序取图；失败则退回按文件名排序。"""
    with zipfile.ZipFile(path) as z:
        z.extractall(tmp)
        opf = None
        cpath = os.path.join(tmp, 'META-INF', 'container.xml')
        if os.path.exists(cpath):
            m = re.search(r'full-path="([^"]+\.opf)"', open(cpath, encoding='utf-8', errors='ignore').read())
            if m:
                opf = m.group(1)
        seq_files = []
        if opf and os.path.exists(os.path.join(tmp, opf)):
            base = os.path.dirname(opf)
            txt = open(os.path.join(tmp, opf), encoding='utf-8', errors='ignore').read()
            items = dict(re.findall(r'<item\b[^>]*\bid="([^"]+)"[^>]*\bhref="([^"]+)"', txt))
            if not items:
                items = dict((h, i) for i, h in re.findall(r'<item\b[^>]*\bhref="([^"]+)"[^>]*\bid="([^"]+)"', txt))
            spine = re.findall(r'<itemref\b[^>]*\bidref="([^"]+)"', txt)
            seen = set()
            for idref in spine:
                href = items.get(idref)
                if not href:
                    continue
                page_path = os.path.join(tmp, base, href)
                if not os.path.exists(page_path):
                    continue
                if href.lower().endswith(IMG_EXT):
                    cand = [page_path]
                else:  # XHTML 页面：取其中的 <img src>
                    html = open(page_path, encoding='utf-8', errors='ignore').read()
                    cand = [os.path.join(os.path.dirname(page_path), s)
                            for s in re.findall(r'<img[^>]+src="([^"]+)"', html)]
                for c in cand:
                    c = os.path.normpath(c)
                    if c not in seen and os.path.exists(c):
                        seen.add(c)
                        seq_files.append(c)
        if not seq_files:  # 退回：所有图片按名字排
            for root, _, fs in os.walk(tmp):
                for f in fs:
                    if f.lower().endswith(IMG_EXT):
                        seq_files.append(os.path.join(root, f))
            seq_files = natural_order(seq_files)
    return seq_files


def render_pdf(path, out_dir, dpi):
    try:
        import fitz  # PyMuPDF
    except Exception:
        fitz = None
    if fitz is not None:
        doc = fitz.open(path)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            pix.save(os.path.join(out_dir, f'p{i + 1:03d}.png'))
        return len(doc)
    if shutil.which('pdftoppm'):
        stem = os.path.join(out_dir, 'pdfpage')
        subprocess.run(['pdftoppm', '-jpeg', '-r', str(dpi), path, stem], check=True)
        return len([f for f in os.listdir(out_dir) if f.startswith('pdfpage')])
    raise SystemExit('输入是 PDF，但没有可用的渲染工具：请安装 PyMuPDF（pip install pymupdf）或 poppler（pdftoppm）。')


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    src, dst = os.path.abspath(args[0]), os.path.abspath(args[1])
    dpi = 150
    if '--dpi' in sys.argv:
        dpi = int(sys.argv[sys.argv.index('--dpi') + 1])
    if not os.path.exists(src):
        raise SystemExit(f'找不到素材: {src}')
    os.makedirs(dst, exist_ok=True)
    if os.listdir(dst):
        print(f'注意：输出目录已有文件，继续会覆盖同名页: {dst}')

    ext = os.path.splitext(src)[1].lower()
    if os.path.isdir(src):
        imgs = [os.path.join(src, f) for f in os.listdir(src) if f.lower().endswith(IMG_EXT)]
        seq_files = natural_order(imgs)
        n = 0
        for i, f in enumerate(seq_files, 1):
            save_copy(f, dst, i)
            n += 1
    elif ext == '.pdf':
        tmp = tempfile.mkdtemp(prefix='comic_pdf_')
        try:
            render_pdf(src, tmp, dpi)
            pages = natural_order([os.path.join(tmp, f) for f in os.listdir(tmp)])
            for i, f in enumerate(pages, 1):
                save_copy(f, dst, i)
            n = len(pages)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    elif ext == '.epub':
        tmp = tempfile.mkdtemp(prefix='comic_epub_')
        try:
            pages = extract_epub(src, tmp)
            for i, f in enumerate(pages, 1):
                save_copy(f, dst, i)
            n = len(pages)
            if n == 0:
                raise SystemExit('EPUB 里没找到页面图片。')
            print('注意：EPUB 内图片通常为低清（适合阅读、不适合 OCR/标注），优先用 CBR/CBZ 原画质。')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    elif ext in ('.zip', '.cbz'):
        tmp = tempfile.mkdtemp(prefix='comic_zip_')
        try:
            extract_zip(src, tmp)
            imgs = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs if f.lower().endswith(IMG_EXT)]
            pages = natural_order(imgs)
            for i, f in enumerate(pages, 1):
                save_copy(f, dst, i)
            n = len(pages)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    elif ext in ('.cbr', '.rar', '.cb7', '.7z'):
        tmp = tempfile.mkdtemp(prefix='comic_rar_')
        try:
            extract_with_tool(src, tmp)
            imgs = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs if f.lower().endswith(IMG_EXT)]
            pages = natural_order(imgs)
            for i, f in enumerate(pages, 1):
                save_copy(f, dst, i)
            n = len(pages)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    else:
        raise SystemExit(f'不支持的素材格式: {ext}。支持 .cbz/.zip/.cbr/.rar/.cb7/.7z/.pdf/.epub 或图片文件夹。')

    if n == 0:
        raise SystemExit('没解出任何页面图片，请检查素材是否正常。')
    try:
        from PIL import Image
        w, h = Image.open(os.path.join(dst, 'p001.jpg')).size
        print(f'首张页面尺寸: {w}x{h}' + ('（偏小，可能是低清版本）' if w < 1200 else ''))
    except Exception:
        pass
    print(f'已解出 {n} 页 -> {dst}')
    print('页序 = 文件名编号：p001.jpg 是第 1 页（和台词 md 的“第 N 页”一一对应）。')


if __name__ == '__main__':
    main()