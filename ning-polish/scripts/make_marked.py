#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由原文和润色版生成审校版骨架。

编号和「第 X 段第 Y 句」由脚本算，人只填「规则依据」和「说明」。

用法:
    python3 make_marked.py 原文.md 润色版.md
    python3 make_marked.py 原文.md 润色版.md -o 原文标题-审校版-v1.md

规则:
    以 > 开头的引用块整段原样复现，不加任何标记。
    段落一一对应，按段内句子对齐；整句重写写成 ~~原句~~**新句**。
"""

import argparse
import difflib
import re
import sys
from pathlib import Path

SENT = "。！？!?"
INDEX_HEADER = """| 编号 | 位置 | 规则依据 | 说明 |
| --- | --- | --- | --- |"""

CHECKLIST = """- 规则 1 原意不变：
- 规则 2 保留称呼：
- 规则 3 表达自然：
- 规则 4 术语适配：
- 规则 5 语气恰当：
- 规则 6 句子清楚：
- 规则 7 搭配自然：
- 规则 8 突出重点：
- 规则 9 表达具体：
- 规则 10 保留判断：
- 规则 11 指代清楚：
- 规则 12 标点恰当：
- 规则 13 范围清楚：
- 规则 14 条件不变："""


def load(path):
    p = Path(path)
    if not p.is_file():
        raise SystemExit("文件不存在: %s" % path)
    return p.read_text(encoding="utf-8")


def split_title(text):
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip():
            if re.match(r"^#\s", ln.strip()):
                return ln.strip(), "\n".join(lines[:i] + lines[i + 1:])
            break
    return None, text


def paragraphs(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def split_sentences(p):
    out, buf = [], ""
    for ch in p:
        buf += ch
        if ch in SENT:
            out.append(buf)
            buf = ""
    if buf.strip():
        out.append(buf)
    return [s for s in out if s.strip()]


def is_quote(p):
    return all(ln.strip().startswith(">") for ln in p.splitlines() if ln.strip())


def mark_paragraph(old_p, new_p, state):
    """返回 (带标记的段落, 本段改动列表)。state 里带着编号和位置。"""
    if is_quote(old_p):
        if old_p != new_p:
            raise ValueError("引用块与原文不一致，无法生成审校版")
        return old_p, []
    if any(line.lstrip().startswith(">") for line in old_p.splitlines()) and old_p != new_p:
        raise ValueError("段落混有引用行且发生改动，请分开引用块后核对")

    sa, sb = split_sentences(old_p), split_sentences(new_p)
    if sa == sb:
        return new_p, []

    sm = difflib.SequenceMatcher(None, sa, sb, autojunk=False)
    pieces, changes = [], []
    pos = 0  # 原段里已经走过的句数

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            pieces.extend(sa[i1:i2])
            pos += i2 - i1
            continue

        olds, news = sa[i1:i2], sb[j1:j2]
        n = max(len(olds), len(news))
        for k in range(n):
            o = olds[k] if k < len(olds) else ""
            w = news[k] if k < len(news) else ""
            if not o and not w:
                continue
            state["n"] += 1
            num = "〔%02d〕" % state["n"]
            body = ("~~%s~~" % o if o else "") + ("**%s**" % w if w else "")
            pieces.append(num + body)
            changes.append({
                "num": "%02d" % state["n"],
                "pos": "第 %d 段第 %d 句" % (state["p"], pos + k + 1),
            })
        pos += len(olds)

    return "".join(pieces), changes


def main():
    ap = argparse.ArgumentParser(description="由原文和润色版生成审校版")
    ap.add_argument("original", help="原文 markdown")
    ap.add_argument("polished", help="润色版 markdown")
    ap.add_argument("-o", "--output", help="输出文件，默认按润色版文件名推")
    args = ap.parse_args()

    orig_path, pol_path = Path(args.original), Path(args.polished)
    title_old, body_old = split_title(load(args.original))
    title_new, body_new = split_title(load(args.polished))

    if title_old:
        retained_title, remaining = split_title(body_new)
        if retained_title != title_old:
            raise SystemExit("原文一级标题未在交付标签后原样保留")
        body_new = remaining

    pa, pb = paragraphs(body_old), paragraphs(body_new)
    if len(pa) != len(pb):
        raise SystemExit("原文 %d 段，润色版 %d 段，段落数不一致；请先核对" % (len(pa), len(pb)))

    if title_new:
        out_title = re.sub(r"润色版", "审校版", title_new)
    elif title_old:
        out_title = "# %s-审校版-v1" % re.sub(r"^#\s*", "", title_old)
    else:
        out_title = "# 原文标题-审校版-v1"

    if args.output:
        out_path = Path(args.output)
    else:
        m = re.match(r"(.+)-润色版-(v\d+)\.md$", pol_path.name)
        out_path = pol_path.with_name("%s-审校版-%s.md" % (m.group(1), m.group(2)) if m else "审校版.md")

    state = {"n": 0, "p": 0}
    blocks, changes = [], []
    for i in range(max(len(pa), len(pb))):
        state["p"] = i + 1
        if i >= len(pa):
            state["n"] += 1
            blocks.append("〔%02d〕**%s**" % (state["n"], pb[i]))
            changes.append({"num": "%02d" % state["n"], "pos": "第 %d 段（原文没有）" % (i + 1)})
            continue
        if i >= len(pb):
            state["n"] += 1
            blocks.append("〔%02d〕~~%s~~" % (state["n"], pa[i]))
            changes.append({"num": "%02d" % state["n"], "pos": "第 %d 段（润色版缺）" % (i + 1)})
            continue
        try:
            text, ch = mark_paragraph(pa[i], pb[i], state)
        except ValueError as exc:
            raise SystemExit("第 %d 段：%s" % (i + 1, exc))
        blocks.append(text)
        changes.extend(ch)

    rows = "\n".join("| %s | %s | 规则（待填） |  |" % (c["num"], c["pos"]) for c in changes)

    doc = "\n".join([
        out_title,
        "",
        "> 原文来源：%s" % orig_path.name,
        "> 对应润色版：%s" % pol_path.name,
        "> 改动总数：%d 处" % len(changes),
        "> 按规则分布：<待填>",
        "> 自检结论：<待填>",
        "",
        "## 全文（修订标记）",
        "",
        "\n\n".join(([title_old] if title_old else []) + blocks),
        "",
        "## 改动索引",
        "",
        INDEX_HEADER,
        rows if rows else "| | | | |",
        "",
        "## 自检结论",
        "",
        CHECKLIST,
        "- 边界核对：段落数 %d/%d、标题数、事实与专有名词、立场、内容增减、引用块逐字一致：" % (len(pb), len(pa)),
        "",
    ])

    try:
        with out_path.open("x", encoding="utf-8") as output:
            output.write(doc)
    except FileExistsError:
        raise SystemExit("输出文件已存在，未覆盖：%s" % out_path)
    print("已生成 %s" % out_path, file=sys.stderr)
    print("段落 %d/%d，改动 %d 处" % (len(pb), len(pa), len(changes)), file=sys.stderr)
    if not changes:
        print("提示：没有识别到改动，检查两份文件是不是同一版", file=sys.stderr)


if __name__ == "__main__":
    main()
