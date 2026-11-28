#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ning-polish 润色结果机械自检。

只用 Python 标准库，不联网、不装依赖、不写文件。

用法:
    python3 check_rules.py 润色版.md --original 原文.md
    python3 check_rules.py 审校版.md --original 原文.md
    python3 check_rules.py 润色版.md --json

判定口径:
    HARD 违例必须为 0；仍需人工核对，不能仅凭脚本交付。
    SOFT 是提示，要人工判断；不为消提示去改事实和立场。

两条豁免，写死在代码里，不是可选项:
    1. 以 > 开头的引用块跳过文风检查；提供原文时仍会核对引用块。
    2. 审校版里 ~~原文~~ 片段跳过。（那里本来就该是原文）
"""

import argparse
import json
import re
import sys
from pathlib import Path

# 规则 5：说教感
SOFT_PREACH = ["你应该", "必须", "你应当", "务必", "切记", "要记住", "应当", "一定要"]

# 规则 3：书面语与公文腔（只收高精度词，报得准才有用）
SOFT_BOOKISH = [
    "综上所述", "由此可见", "值得注意的是", "本文旨在",
    "不可否认", "换言之", "不再赘述", "毋庸置疑",
]

# 规则 4：面向非研发学员的术语（命中不等于违规，看有没有就地讲清）
SOFT_TERM = [
    "RAG", "LLM", "Agent", "Prompt", "Token", "Embedding",
    "API", "MCP", "向量", "检索增强", "微调", "上下文窗口", "智能体",
]

# 规则 10：消极表达（原文本身是否定判断时保留事实）
SOFT_NEGATIVE = ["痛点", "束手无策", "做不到位", "没做到位", "失败率", "缺陷"]

# 规则 7：疑似动词连用
SOFT_VERB_CHAIN = [
    "搭建支持", "构建支撑", "制定支持", "推动落地",
    "实现了提升", "进行了优化", "做出改变",
]

# 规则 6：句长仅作提示，是否拆分由人工判断。
LONG_SOFT = 30
LONG_HARD = 45
SENTENCE_END = "。！？!?"


def load(path):
    p = Path(path)
    if not p.is_file():
        raise SystemExit("文件不存在: %s" % path)
    return p.read_text(encoding="utf-8")


def split_title(text):
    """剥掉首行一级标题，返回 (标题, 余下正文)。"""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip():
            if re.match(r"^#\s", ln.strip()):
                return ln.strip(), "\n".join(lines[:i] + lines[i + 1:])
            break
    return None, text


def norm_title(t):
    if not t:
        return ""
    t = re.sub(r"\s*-(?:润色版|审校版)-v\d+$", "", t.strip())
    return t.lstrip("#").strip()


def checkable(text):
    """去掉引用块、表格行、代码块、标题行，剩下的才做文本检查。"""
    out, in_code = [], False
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if s.startswith(">") or s.startswith("|") or s.startswith("#"):
            continue
        out.append(ln)
    return "\n".join(out)


def quote_blocks(text):
    """提取 Markdown 引用块，代码围栏里的 > 不算引用。"""
    blocks, current, fence = [], [], None
    for line in text.splitlines():
        stripped = line.lstrip()
        match = re.match(r"^(`{3,}|~{3,})", stripped)
        if match:
            marker = match.group(1)
            if fence is None:
                if current:
                    blocks.append("\n".join(current))
                    current = []
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
            continue
        if fence is None and stripped.startswith(">"):
            current.append(line)
        elif current:
            blocks.append("\n".join(current))
            current = []
    if current:
        blocks.append("\n".join(current))
    return blocks


def paragraphs(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def headings(text):
    return [ln.strip() for ln in text.splitlines() if re.match(r"^#{1,6}\s", ln.strip())]


def sentences(text):
    parts = re.split(r"[%s]" % re.escape(SENTENCE_END), text)
    return [s.strip() for s in parts if s.strip()]


def hits(text, words):
    out = {}
    for w in words:
        n = text.count(w)
        if n:
            out[w] = n
    return out


def is_marked(text):
    return "## 改动索引" in text or re.search(r"〔\d{1,3}〕", text) is not None


def marked_body(text):
    """审校版只检查「全文（修订标记）」那一段，元信息和自检清单不算正文。"""
    m = re.search(r"##\s*全文（修订标记）(.*?)(?=\n##\s*改动索引)", text, re.S)
    return m.group(1) if m else text


def unmark(text):
    """把修订标记还原成润色后的正文，用于统计和文本检查。"""
    text = re.sub(r"〔\d{1,3}〕", "", text)
    text = re.sub(r"~~.+?~~", "", text, flags=re.S)
    return text.replace("**", "")


def check_markers(text, hard):
    """审校版：编号连续、编号与索引表行数一致。"""
    nums = [int(n) for n in re.findall(r"〔(\d{1,3})〕", text)]
    if not nums:
        return 0
    expect = list(range(1, len(nums) + 1))
    if nums != expect:
        bad = next(i for i, (a, b) in enumerate(zip(nums, expect), 1) if a != b)
        hard.append("审校版：改动编号在第 %d 处断开（应为 %d，实际 %d），须从 01 起连续"
                    % (bad, bad, nums[bad - 1]))

    rows, in_index = 0, False
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("## "):
            in_index = "改动索引" in s
            continue
        if in_index and re.match(r"^\|\s*\d{1,3}\s*\|", s):
            rows += 1
    if rows != len(nums):
        hard.append("审校版：正文标了 %d 处改动，索引表有 %d 行，须一一对应" % (len(nums), rows))
    return len(nums)


def analyze(polished, original=None, allow_paragraph_changes=False, allow_title_changes=False):
    hard, soft, info = [], [], {}
    marked = is_marked(polished)

    title_now, body_now = split_title(polished)
    if marked:
        body_now = unmark(marked_body(body_now))
    scan = checkable(body_now)

    n_ent = len(re.findall(r"&#x?[0-9A-Fa-f]+;", scan))
    if n_ent:
        soft.append("交付前：发现 %d 处 HTML 实体；对照原文，确认是否为编辑时新增，不要改动原有内容" % n_ent)

    if marked:
        info["审校版改动处数"] = check_markers(polished, hard)

    p_now = paragraphs(body_now)
    info["润色后段落数"] = len(p_now)
    info["润色后字数"] = len(scan)
    if title_now:
        info["标题行"] = title_now
    else:
        soft.append("交付：首行没有一级标题，按交付规范应写「# 原文标题-润色版-vN」")

    if original is not None:
        title_old, body_old = split_title(original)
        if title_old and title_now and (norm_title(title_old) == norm_title(title_now) or allow_title_changes):
            retained_title, remaining = split_title(body_now)
            if retained_title == title_old or (allow_title_changes and retained_title):
                if retained_title != title_old:
                    soft.append("规则1：原文一级标题已修改，请核对标题修改授权")
                body_now = remaining
                scan = checkable(body_now)
                p_now = paragraphs(body_now)
                info["润色后段落数"] = len(p_now)
                info["润色后字数"] = len(scan)
            else:
                (soft if allow_title_changes else hard).append("规则1：原文一级标题未在交付标签后原样保留，请核对标题修改授权")
        p_old = paragraphs(body_old)
        if quote_blocks(body_old) != quote_blocks(body_now):
            hard.append("规则1：引用块与原文不一致，请逐块核对")
        scan_old = checkable(original)
        info["原文段落数"] = len(p_old)
        info["原文字数"] = len(scan_old)
        info["字数比"] = round(len(scan) / max(1, len(scan_old)), 3)

        if title_old and title_now and norm_title(title_old) != norm_title(title_now):
            (soft if allow_title_changes else hard).append("交付：标题行「%s」和原文标题「%s」不同，请核对标题修改授权"
                                                         % (title_now, title_old))

        if len(p_now) != len(p_old):
            message = "规则1：段落数从 %d 变为 %d，请核对信息与顺序" % (len(p_old), len(p_now))
            (soft if allow_paragraph_changes else hard).append(message)
        h_now, h_old = headings(body_now), headings(body_old)
        info["润色后标题数"] = len(h_now)
        info["原文标题数"] = len(h_old)
        if len(h_now) != len(h_old):
            (soft if allow_title_changes else hard).append("规则1：正文内小标题数从 %d 变为 %d，请核对标题修改授权" % (len(h_old), len(h_now)))
        elif h_now != h_old:
            (soft if allow_title_changes else hard).append("规则1：原有小标题的文字被改动，请核对标题修改授权")

        if len(scan) and len(scan_old):
            if info["字数比"] < 0.80:
                soft.append("规则1：字数比 %.3f，可能有内容删减，逐段核对" % info["字数比"])
            if info["字数比"] > 1.20:
                soft.append("规则1：字数比 %.3f，可能有内容增写，逐段核对" % info["字数比"])

    ss = sentences(scan)
    over_hard = [s for s in ss if len(s) > LONG_HARD]
    over_soft = [s for s in ss if LONG_SOFT < len(s) <= LONG_HARD]
    info["句子数"] = len(ss)
    info["平均句长"] = round(sum(len(s) for s in ss) / max(1, len(ss)), 1)
    info["超过 %d 字的句子" % LONG_HARD] = len(over_hard)
    info["%d 到 %d 字的句子" % (LONG_SOFT, LONG_HARD)] = len(over_soft)
    if over_hard:
        soft.append("规则6：有 %d 句超过 %d 字，请判断是否需要拆句；例：%s"
                    % (len(over_hard), LONG_HARD, over_hard[0][:40]))
    if over_soft:
        soft.append("规则6：有 %d 句在 %d 到 %d 字之间，看看能不能拆；例：%s"
                    % (len(over_soft), LONG_SOFT, LONG_HARD, over_soft[0][:40]))

    for label, words, rule, note in [
        ("说教／命令式", SOFT_PREACH, "规则5", "人工判断，原文引语可保留"),
        ("书面语／公文腔", SOFT_BOOKISH, "规则3", "人工判断"),
        ("技术术语", SOFT_TERM, "规则4", "根据读者判断是否需要解释，保留准确性"),
        ("消极表达", SOFT_NEGATIVE, "规则10", "原文本身是否定判断时保事实、只调表达"),
        ("疑似动词连用", SOFT_VERB_CHAIN, "规则7", "人工判断"),
    ]:
        found = hits(scan, words)
        if found:
            soft.append("%s：%s 命中 %s（%s）" % (rule, label, found, note))

    n_dash = scan.count("——")
    if n_dash:
        soft.append("规则12：破折号 %d 处，能自然换成其他标点或句式时优先调整；必要用法保留" % n_dash)

    vague = re.findall(r"(?:一些|各种|这类|那种)[^，。；\n]{0,6}(?:东西|情况|事情)|各种情况|这类情况", scan)
    if vague:
        soft.append("规则13：空泛说法 %d 处（%s），看同句有没有范围限定"
                    % (len(vague), "、".join(sorted(set(vague))[:3])))

    zhijie = re.findall(r"只要[^。；\n]{0,25}?就", scan)
    if zhijie:
        soft.append("规则14：「只要…就」%d 处（%s），核对原文是不是「如果…可以」，别把建议收紧成规则"
                    % (len(zhijie), zhijie[0]))

    # 修辞限量：反差句和问句各不超过字数/500
    n_fancha = len(re.findall(r"不是[^。！？\n]{0,30}?而是|不在[^。！？\n]{0,30}?而在", scan))
    n_shewen = scan.count("？") + scan.count("?")
    budget = max(1, round(len(scan) / 500))
    info["反差句"] = n_fancha
    info["问句"] = n_shewen
    info["修辞频次参考值（每 500 字各 1 处）"] = budget
    if n_fancha > budget:
        soft.append("文风：反差句 %d 处，是否过密请结合原文及作者风格判断" % n_fancha)
    if n_shewen > budget:
        soft.append("文风：问句 %d 处，是否过密请结合原文及作者风格判断" % n_shewen)

    return {"hard": hard, "soft": soft, "info": info, "passed": len(hard) == 0}


def main():
    ap = argparse.ArgumentParser(description="ning-polish 润色结果自检")
    ap.add_argument("polished", help="润色版或审校版 markdown")
    ap.add_argument("--original", help="原文 markdown，给了才核对段落数、标题、字数比")
    ap.add_argument("--allow-paragraph-changes", action="store_true", help="用户明确允许调整分段时，将段落数差异作为提示")
    ap.add_argument("--allow-title-changes", action="store_true", help="用户明确允许修改标题时，将标题差异作为提示")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = ap.parse_args()

    result = analyze(load(args.polished), load(args.original) if args.original else None, args.allow_paragraph_changes, args.allow_title_changes)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("=== ning-polish 自检 ===")
        print("HARD 违例（必须为 0）: %d" % len(result["hard"]))
        for x in result["hard"]:
            print("  [X] " + x)
        print("SOFT 提示（人工判断）: %d" % len(result["soft"]))
        for x in result["soft"]:
            print("  [!] " + x)
        print("统计:")
        for k, v in result["info"].items():
            print("  %s: %s" % (k, v))
        print("结论: %s" % ("机械检查无硬错误，仍需完成人工核对" if result["passed"] else "发现硬错误，请核对后重试"))

    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
