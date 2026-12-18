#!/usr/bin/env python3
"""把做好中文标注的页面重新打包成一本漫画：CBZ 或 PDF（只用 Python + Pillow，不装额外包）。

输出格式规则（与输入一致）：
  - 输入是 CBZ/CBR/ZIP/RAR/7z/CB7/EPUB/图片文件夹 → 输出 CBZ
  - 输入是 PDF → 输出 PDF
本脚本不关心输入是什么，按 --out 的扩展名决定输出格式。

用法:
    python3 pack_book.py --out "输出.cbz" 图片或目录 [图片或目录 ...] [选项]
    python3 pack_book.py --out "输出.pdf" 图片或目录 [图片或目录 ...] [选项]

选项（都可不填）:
    --title "标题"    --series "系列名"    --number 期号
    --lang zh         --sort name|arg      多个目录/文件时的顺序（默认按命令行顺序，目录内按自然排序）
    --no-meta         CBZ 里不放 ComicInfo.xml
    --replace         如果输出文件已存在则覆盖（默认拒绝覆盖）

说明:
  - 每页按顺序命名 p001.jpg、p002.jpg …，保证阅读器按页序显示
  - JPG 原样打包，不重新压缩；PNG 等转为 JPG(q95) 再打包
  - CBZ 内附 ComicInfo.xml（标题/系列/期号/页数/语言），主流漫画库可识别
  - PDF 直接嵌入 JPG 字节（DCTDecode），不二次压缩，一页一张图
"""
import io
import os
import re
import sys
import zipfile

from PIL import Image

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff')


def natkey(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def collect_pages(args):
    pages = []
    for a in args:
        if os.path.isdir(a):
            fs = [os.path.join(a, f) for f in os.listdir(a) if f.lower().endswith(IMG_EXT)]
            pages.extend(sorted(fs, key=lambda p: natkey(os.path.basename(p))))
        elif os.path.isfile(a) and a.lower().endswith(IMG_EXT):
            pages.append(a)
        else:
            raise SystemExit(f'不是图片也不是图片目录: {a}')
    if not pages:
        raise SystemExit('没有可打包的图片')
    return pages


def page_jpeg_bytes(path):
    """返回该页的 JPEG 字节：JPG 原样读，其它格式用 Pillow 转 JPG(q95)。返回 (bytes, w, h, mode)"""
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.jpg', '.jpeg'):
        data = open(path, 'rb').read()
        im = Image.open(io.BytesIO(data))
        return data, im.size[0], im.size[1], im.mode
    im = Image.open(path)
    if im.mode in ('RGBA', 'LA', 'P'):
        bg = Image.new('RGB', im.size, (255, 255, 255))
        im2 = im.convert('RGBA')
        bg.paste(im2, mask=im2.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    buf = io.BytesIO()
    im.save(buf, format='JPEG', quality=95)
    return buf.getvalue(), im.size[0], im.size[1], 'RGB'


def comic_info_xml(opts, n):
    def esc(s):
        return (s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    lines = ['<?xml version="1.0" encoding="utf-8"?>', '<ComicInfo xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">']
    if opts.get('title'):
        lines.append(f'  <Title>{esc(opts["title"])}</Title>')
    if opts.get('series'):
        lines.append(f'  <Series>{esc(opts["series"])}</Series>')
    if opts.get('number'):
        lines.append(f'  <Number>{esc(str(opts["number"]))}</Number>')
    lines.append(f'  <PageCount>{n}</PageCount>')
    lines.append('  <LanguageISO>zh</LanguageISO>')
    lines.append('</ComicInfo>')
    return '\n'.join(lines).encode('utf-8')


def write_cbz(out, pages, opts):
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
        for i, p in enumerate(pages, 1):
            data, _, _, _ = page_jpeg_bytes(p)
            z.writestr(f'p{i:03d}.jpg', data)
        if not opts.get('no_meta'):
            z.writestr('ComicInfo.xml', comic_info_xml(opts, len(pages)))


def write_pdf(out, pages, opts):
    """最小 PDF 1.4：每个页面一张整页 JPEG（/DCTDecode），JPEG 字节原样嵌入不重压。"""
    objs = []  # 每个元素是 bytes（不含 "N 0 obj" 包装）

    def add(b):
        objs.append(b)
        return len(objs)  # 对象号从 1 起

    # 占位：1=Catalog, 2=Pages
    add(b'')  # 1 placeholder
    add(b'')  # 2 placeholder
    page_ids = []
    for p in pages:
        data, w, h, mode = page_jpeg_bytes(p)
        # 页面尺寸用 72dpi 下的像素尺寸（图片以 1:1 像素铺满页面，阅读器按屏幕缩放）
        pw, ph = w, h
        img_id = add(
            b'<< /Type /XObject /Subtype /Image /Width ' + str(w).encode() + b' /Height ' + str(h).encode() +
            b' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + str(len(data)).encode() +
            b' >>\nstream\n' + data + b'\nendstream'
        )
        content = f'q {pw} 0 0 {ph} 0 0 cm /Im0 Do Q'.encode()
        content_id = add(
            b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream'
        )
        page_id = add(
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + f'{pw} {ph}'.encode() + b'] ' +
            b'/Resources << /XObject << /Im0 ' + str(img_id).encode() + b' 0 R >> >> ' +
            b'/Contents ' + str(content_id).encode() + b' 0 R >>'
        )
        page_ids.append(page_id)

    kids = b' '.join(str(i).encode() + b' 0 R' for i in page_ids)
    objs[0] = b'<< /Type /Catalog /Pages 2 0 R >>'
    objs[1] = b'<< /Type /Pages /Kids [' + kids + b'] /Count ' + str(len(page_ids)).encode() + b' >>'

    if opts.get('title'):
        t = opts['title'].encode('utf-16-be')
        info_id = add(b'<< /Title <FEFF' + t.hex().upper().encode() + b'> >>')
        info_ref = f' /Info {info_id} 0 R'.encode()
    else:
        info_ref = b''

    buf = io.BytesIO()
    buf.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0]
    for i, ob in enumerate(objs, 1):
        offsets.append(buf.tell())
        buf.write(f'{i} 0 obj\n'.encode())
        buf.write(ob)
        buf.write(b'\nendobj\n')
    xref_pos = buf.tell()
    buf.write(f'xref\n0 {len(objs) + 1}\n'.encode())
    buf.write(b'0000000000 65535 f \n')
    for off in offsets[1:]:
        buf.write(f'{off:010d} 00000 n \n'.encode())
    buf.write(b'trailer\n<< /Size ' + str(len(objs) + 1).encode() + b' /Root 1 0 R' + info_ref + b' >>\n')
    buf.write(b'startxref\n' + str(xref_pos).encode() + b'\n%%EOF\n')
    open(out, 'wb').write(buf.getvalue())


def main():
    argv = sys.argv[1:]
    opts = {}
    pages_args = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ('--out', '--title', '--series', '--number', '--lang', '--sort'):
            if i + 1 >= len(argv):
                raise SystemExit(f'{a} 缺少参数')
            opts[a[2:]] = argv[i + 1]
            i += 2
        elif a in ('--no-meta', '--replace'):
            opts[a[2:]] = True
            i += 1
        elif a in ('-h', '--help'):
            print(__doc__)
            return
        else:
            pages_args.append(a)
            i += 1
    if 'out' not in opts or not pages_args:
        print(__doc__)
        sys.exit(1)
    out = os.path.abspath(opts['out'])
    if os.path.exists(out) and not opts.get('replace'):
        raise SystemExit(f'输出已存在（加 --replace 才覆盖）: {out}')
    pages = collect_pages(pages_args)
    ext = os.path.splitext(out)[1].lower()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if ext == '.cbz':
        write_cbz(out, pages, opts)
    elif ext == '.pdf':
        write_pdf(out, pages, opts)
    else:
        raise SystemExit('输出扩展名只支持 .cbz 或 .pdf')
    size = os.path.getsize(out) / 1048576
    print(f'已打包 {len(pages)} 页 -> {out}  ({size:.1f} MB, {ext[1:].upper()})')
    print('页序: ' + ', '.join(os.path.basename(p) for p in pages[:3]) + (' …' if len(pages) > 3 else ''))


if __name__ == '__main__':
    main()