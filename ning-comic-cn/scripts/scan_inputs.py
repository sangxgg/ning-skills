#!/usr/bin/env python3
"""扫描一个目录（或单个文件），盘点漫画素材与已有进度，给出结构化报告。

用法:
    python3 scan_inputs.py <目录或文件> [--json]

报告内容:
  1) 传的是 <总目录>（下辖多本书文件夹）时，逐个书文件夹分别报告
  2) 每个素材：文件名、格式、大小、页数、页序首尾、疑似期号
  3) 是否已有书文件夹结构（一书一文件夹：标注页/成书/输入物/中间产物）或旧结构（汉化工具+台词翻译），已有产物（台词 md / 标注页 / 成书 / 配置 / 解页）
  4) 疑似问题和下一步建议

只读操作，不改任何文件。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff')
COMIC_EXT = ('.cbr', '.cbz', '.zip', '.rar', '.7z', '.cb7', '.pdf', '.epub')
ISSUE_PATTERNS = [
    r'#\s*(\d{1,3})',
    r'第\s*(\d{1,3})\s*[话话期卷]',
    r'(?:issue|ep|chapter|ch|vol)\s*[-_. ]?(\d{1,3})',
    r'(?:^|[\s_\-\(\[\.])(\d{2,3})(?:[\s_\)\]\.\-]|$)',   # 000 / 01 / 12 之类
]


def natkey(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def count_images(names):
    return sorted([n for n in names if n.lower().endswith(IMG_EXT)], key=natkey)


def guess_issue(name):
    stem = os.path.splitext(os.path.basename(name))[0]
    for pat in ISSUE_PATTERNS:
        m = re.search(pat, stem, flags=re.I)
        if m:
            return m.group(1)
    return None


def probe_comic(path):
    ext = os.path.splitext(path)[1].lower()
    info = {'format': ext.lstrip('.'), 'pages': None, 'first': None, 'last': None, 'note': ''}
    try:
        if ext in ('.cbz', '.zip', '.epub'):
            with zipfile.ZipFile(path) as z:
                imgs = count_images([n for n in z.namelist() if not n.endswith('/') and '__MACOSX' not in n])
                if ext == '.epub':
                    # EPUB 里图片可能包在 xhtml 中，只统计单独图片文件
                    imgs = [n for n in imgs if not n.lower().endswith(('.html', '.xhtml', '.opf', '.ncx'))]
                    info['note'] = 'EPUB 图片通常为低清；按 spine 顺序解页，页数可能含封面/彩蛋页'
                info['pages'] = len(imgs)
                if imgs:
                    info['first'], info['last'] = os.path.basename(imgs[0]), os.path.basename(imgs[-1])
                if not imgs:
                    info['note'] = (info['note'] + ' ' if info['note'] else '') + 'ZIP 内没找到图片（可能 EPub 用 XHTML 包图，解页时会处理）'
        elif ext in ('.cbr', '.rar', '.cb7', '.7z', '.pdf'):
            if ext == '.pdf':
                try:
                    import fitz  # PyMuPDF
                    doc = fitz.open(path)
                    info['pages'] = doc.page_count
                    info['note'] = 'PDF：解页时按 150dpi 渲染成图'
                except Exception:
                    info['note'] = 'PDF：尚未安装 PyMuPDF/pdftoppm，无法预读页数（解页时需要）'
            else:
                tool = shutil.which('bsdtar') or shutil.which('7z') or shutil.which('7zz') or shutil.which('unrar')
                if not tool:
                    info['note'] = '缺解包工具（bsdtar/7z/unrar），无法预读'
                else:
                    cmd = [tool, '-tf', path]
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                    names = [l.strip() for l in r.stdout.splitlines() if l.strip()]
                    imgs = count_images(names)
                    info['pages'] = len(imgs)
                    if imgs:
                        info['first'], info['last'] = os.path.basename(imgs[0]), os.path.basename(imgs[-1])
    except Exception as e:  # noqa: BLE001
        info['note'] = f'探测失败: {e}'
    return info


def looks_like_book(d):
    """这个子目录是不是一本书的文件夹（一书一文件夹）。"""
    try:
        subs = set(os.listdir(d))
    except OSError:
        return False
    if subs & {'标注页', '成书', '输入物', '中间产物', '输出物', '汉化工具', '台词翻译'}:
        return True
    if any(x.endswith('中文对照台词.md') for x in subs):
        return True
    return os.path.basename(os.path.normpath(d)).endswith('中文标注版')


def scan_root(base):
    """<总目录>：每个书文件夹单独扫一份。"""
    books = []
    for name in sorted(os.listdir(base), key=natkey):
        p = os.path.join(base, name)
        if name.startswith('.') or name in ('输入物', '中间产物', '输出物', '汉化工具', '台词翻译',
                                            '标注页', '成书', '页面', 'configs', '参考'):
            continue
        if os.path.isdir(p) and looks_like_book(p):
            books.append(scan_dir(p))
    return books


def scan_dir(base):
    """返回这个目录的盘点结果。"""
    base = os.path.abspath(base)
    out = {'path': base, 'comics': [], 'image_dirs': [], 'structure': None, 'progress': {}, 'suggestions': []}

    # 目录结构
    subs = set(os.listdir(base)) if os.path.isdir(base) else set()
    if subs & {'输入物', '中间产物', '标注页', '成书'} or any(x.endswith('中文对照台词.md') for x in subs):
        out['structure'] = '书文件夹（一书一文件夹：标注页/成书/输入物/中间产物）'
    elif {'汉化工具', '台词翻译'} & subs:
        out['structure'] = '旧结构（汉化工具/台词翻译）'
    elif os.path.isdir(base):
        out['structure'] = '未建结构（普通目录）'

    # 素材：扫描 base 及其下最多 2 层子目录（跳过项目内部目录）
    SKIP = {'输入物', '中间产物', '输出物', '汉化工具', '台词翻译', '.venv', '参考',
            'configs', '标注页', '成书', '页面', '工作目录', '__pycache__', '.git'}
    seen = set()
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith('.'))
        depth = os.path.relpath(root, base).count(os.sep)
        if depth >= 2:
            dirs[:] = []
        for f in sorted(files):
            p = os.path.join(root, f)
            if f.lower().endswith(COMIC_EXT) and p not in seen:
                seen.add(p)
                st = os.stat(p)
                rel = os.path.relpath(p, base)
                item = {'file': rel, 'size_mb': round(st.st_size / 1048576, 1),
                        'issue_guess': guess_issue(f)}
                item.update(probe_comic(p))
                out['comics'].append(item)
        if depth >= 1 and root != base:
            imgs = [x for x in files if x.lower().endswith(IMG_EXT)]
            if len(imgs) >= 3:
                rel = os.path.relpath(root, base)
                out['image_dirs'].append({'dir': rel, 'pages': len(imgs), 'issue_guess': guess_issue(rel)})

    # 已有进度
    prog = {}
    def listdir(p):
        return sorted(os.listdir(p)) if os.path.isdir(p) else []
    for cand in ('标注页', '输出物/标注页'):
        p = os.path.join(base, cand)
        if os.path.isdir(p):
            prog['标注页'] = len(listdir(p))
    for cand in ('成书', '输出物/成书'):
        p = os.path.join(base, cand)
        if os.path.isdir(p):
            prog['成书'] = listdir(p)
    md = [x for x in listdir(base) if x.endswith('中文对照台词.md')]
    if md:
        prog['台词md'] = md
    for cand in ('中间产物/configs', '汉化工具/configs'):
        p = os.path.join(base, cand)
        if os.path.isdir(p):
            prog['配置'] = len([x for x in listdir(p) if x.endswith('.json')])
    for cand in ('中间产物/页面', '汉化工具/工作目录'):
        p = os.path.join(base, cand)
        if os.path.isdir(p):
            prog['已解页目录'] = {d: len([x for x in listdir(os.path.join(p, d)) if x.lower().endswith(IMG_EXT)])
                                  for d in listdir(p) if os.path.isdir(os.path.join(p, d))}
    if os.path.isdir(os.path.join(base, '输入物')):
        prog['输入物'] = listdir(os.path.join(base, '输入物'))
    out['progress'] = prog

    # 建议
    if not out['comics'] and not out['image_dirs']:
        if out['structure'] == '书文件夹（一书一文件夹：标注页/成书/输入物/中间产物）':
            out['suggestions'].append('书文件夹里没找到待处理的漫画素材：素材可能已清理，或尚未放入 输入物/；如要继续做请让用户提供原文件。')
        else:
            out['suggestions'].append('目录里没发现可用的漫画素材（CBR/CBZ/ZIP/RAR/7z/PDF/EPUB 或图片文件夹），请让用户确认路径或提供文件。')
    if out['structure'] == '未建结构（普通目录）':
        out['suggestions'].append('还没建书文件夹：确认期号名后，在 <总目录> 下新建 `<期号名> - 中文标注版/`（内含 标注页/、成书/、输入物/、中间产物/），把素材放进 输入物/。')
    # 同一期多版本 / 各格式的汇总建议（去重，避免逐个文件刷屏）
    by_issue = {}
    for c in out['comics']:
        ig = c.get('issue_guess') or '(期号未识别)'
        by_issue.setdefault(ig, []).append(c)
    pdf_need = False
    for ig, items in sorted(by_issue.items(), key=lambda kv: natkey(kv[0])):
        fmts = [x['format'] for x in items]
        if len(items) > 1:
            out['suggestions'].append(
                f'期号 {ig} 有 {len(items)} 个版本（{", ".join(fmts)}）：默认取 CBR/CBZ 原画质（没有就 PDF，最后才 EPUB），其余留作备用；用户指定了版本就听用户的。')
        for x in items:
            if x['size_mb'] < 1 and x['format'] in ('cbz', 'cbr'):
                out['suggestions'].append(f"{x['file']} 只有 {x['size_mb']}MB，可能是低清或采样版，先提醒用户。")
            if x['format'] == 'pdf' and 'PyMuPDF' in x.get('note', ''):
                pdf_need = True
    if pdf_need:
        out['suggestions'].append('有 PDF 素材，但本环境还缺 PDF 渲染工具；确实要解 PDF 时先问用户是否安装（见 environment.md）。')
    if out['structure'] == '旧结构（汉化工具/台词翻译）':
        out['suggestions'].append('检测到旧结构，沿用旧目录/旧命名/旧页序（尾号+1=页序），不要迁移。')
    return out


def print_report(rep):
    print(f"扫描目录: {rep['path']}")
    print(f"目录结构: {rep['structure']}")
    if rep['comics']:
        print(f"\n素材（{len(rep['comics'])} 个）:")
        for c in rep['comics']:
            pages = c['pages'] if c['pages'] is not None else '?'
            extra = f"  首/尾: {c['first']} .. {c['last']}" if c.get('first') else ''
            note = f"  [{c['note']}]" if c.get('note') else ''
            print(f"  - {c['file']} | {c['format']} | {c['size_mb']}MB | {pages} 页 | 疑似期号 {c['issue_guess']}{extra}{note}")
    else:
        print('\n素材: 未发现')
    if rep['image_dirs']:
        print('\n图片文件夹:')
        for d in rep['image_dirs']:
            print(f"  - {d['dir']}/ | {d['pages']} 张 | 疑似期号 {d['issue_guess']}")
    if rep['progress']:
        print('\n已有进度:')
        for k, v in rep['progress'].items():
            print(f"  - {k}: {v}")
    if rep['suggestions']:
        print('\n提示/建议:')
        for s in rep['suggestions']:
            print(f"  - {s}")


def print_book_report(rep):
    """总目录模式：每本书文件夹单独一段。"""
    print(f"\n【书文件夹】{rep['path']}  [{rep['structure']}]")
    if rep['comics']:
        print(f"  素材（{len(rep['comics'])} 个）:")
        for c in rep['comics']:
            pages = c['pages'] if c['pages'] is not None else '?'
            extra = f"  首/尾: {c['first']} .. {c['last']}" if c.get('first') else ''
            note = f"  [{c['note']}]" if c.get('note') else ''
            print(f"  - {c['file']} | {c['format']} | {c['size_mb']}MB | {pages} 页 | 疑似期号 {c['issue_guess']}{extra}{note}")
    else:
        print('  素材: 未发现')
    if rep['image_dirs']:
        for d in rep['image_dirs']:
            print(f"  - 图片文件夹 {d['dir']}/ | {d['pages']} 张 | 疑似期号 {d['issue_guess']}")
    if rep['progress']:
        print('  已有进度:')
        for k, v in rep['progress'].items():
            print(f"  - {k}: {v}")
    if rep['suggestions']:
        print('  提示/建议:')
        for s in rep['suggestions']:
            print(f"  - {s}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        print(__doc__)
        sys.exit(1)
    target = os.path.abspath(args[0])
    books = []
    if os.path.isfile(target):
        item = {'file': os.path.basename(target), 'size_mb': round(os.path.getsize(target) / 1048576, 1),
                'issue_guess': guess_issue(target)}
        item.update(probe_comic(target))
        rep = {'path': os.path.dirname(target), 'comics': [item], 'image_dirs': [],
               'structure': None, 'progress': {}, 'suggestions': []}
    else:
        books = scan_root(target)
        rep = None if books else scan_dir(target)
    if books:
        if '--json' in sys.argv:
            print(json.dumps({'path': target, 'type': '总目录（一书一文件夹）', 'books': books},
                             ensure_ascii=False, indent=2))
        else:
            print(f"扫描 <总目录>: {target}")
            print(f"发现 {len(books)} 个书文件夹（按书分别处理，不要合并）:")
            for i, b in enumerate(books, 1):
                print(f"\n── 第 {i} 本 ──")
                print_book_report(b)
    elif '--json' in sys.argv:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print_report(rep)


if __name__ == '__main__':
    main()