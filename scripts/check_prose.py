#!/usr/bin/env python3
"""检查工作文档成稿的硬禁令与常见模型化形状。只报警，不自动改文。

与 human-writing 的检查器不同：正式文档里冒号引列举、破折号、分点排比和
部分翻案句是规范用法，因此这些项目在这里降为"需要人工判断"，而不是硬失败。
"""

from __future__ import annotations

import argparse
import collections
import re
import sys
from pathlib import Path

# —— 硬失败：出现即要改 ——

HARD_STOPS = (
    "说白了",
    "说穿了",
    "先说结论",
    "推到沟里",
)

HARD_JARGON = (
    "赋能",
    "抓手",
    "商业闭环",
    "价值闭环",
    "能力沉淀",
    "拉通",
    "顶层设计",
    "认知跃迁",
    "价值释放",
    "能力建设",
    "内容矩阵",
    "全链路",
    "组合拳",
    "打开想象空间",
    "结构性机会",
    "关键命题",
    "深层逻辑",
    "技术底座",
    "公共底座",
    "技术主权",
    "单点风险",
    "主脊柱",
    "材料锚点",
    "认知增量",
    "迭代闭环",
)

CONTEXT_JARGON = (
    "沉淀",
    "底层逻辑",
    "降本增效",
    "颗粒度",
    "对齐",
    "协同",
    "链路",
    "生态位",
    "心智",
    "范式",
    "方法论",
    "核心变量",
    "打法",
    "想象空间",
    "闭环",
    "不丢",
)

ROAD_SIGNS = (
    "更微妙的是",
    "还有一层",
    "只说对了一半",
    "值得注意的是",
    "需要指出的是",
    "从某种意义上说",
)

ROAD_STRIP_CHARS = "。！？!? \n"

SOFT_MARKERS = (
    "真正",
    "本质上",
    "更深层次",
    "归根结底",
    "换句话说",
    "不可否认",
    "核心是",
    "关键在于",
    "这意味着",
)

LYRIC_WORDS = (
    "安放",
    "抵达",
    "微光",
    "褶皱",
    "丰盈",
    "滚烫",
    "轻盈",
    "赤裸",
    "剥开",
)

CONJUNCTIONS = (
    "因为",
    "所以",
    "但是",
    "然而",
    "同时",
    "此外",
    "而且",
    "并且",
    "因此",
    "不仅",
)

NOMINALIZATION_PATTERNS = (
    re.compile(r"进行(?:了|一次|一场|着)?[^。，！？\n]{0,10}(?:调整|优化|升级|分析|讨论|沟通|梳理|复盘|迭代|探索|尝试|思考|规划|布局)"),
    re.compile(r"实现了?[^。，！？\n]{0,14}的?[^。，！？\n]{0,6}(?:提升|增长|突破|转变|跃升|落地)"),
    re.compile(r"完成了?对[^。，！？\n]{0,16}的"),
    re.compile(r"起到了?[^。，！？\n]{0,12}的?作用"),
    re.compile(r"具有[^。，！？\n]{0,10}(?:意义|价值)"),
)

PIVOT_PATTERNS = (
    re.compile(r"(?:并)?不是[^。！？\n]{0,90}而是"),
    re.compile(r"并非[^。！？\n]{0,90}而是"),
    re.compile(r"不在于[^。！？\n]{0,90}而在于"),
    re.compile(r"与其说[^。！？\n]{0,90}(?:不如|毋宁|倒不如)"),
    re.compile(r"表面(?:上)?[^。！？\n]{0,90}(?:其实|实际|实则)"),
    re.compile(r"看似[^。！？\n]{0,90}(?:其实|实际|实则)"),
)

# 反面句式：先否定再陈述的翻案腔变体（不等于、并没有说明、不能只看、没有替代）。
NEGATION_PIVOTS = (
    re.compile(r"[^。！？\n]{0,20}不等于[^。！？\n]{0,20}"),
    re.compile(r"并没(?:有|能)?(?:说明|代表|意味着|证明)"),
    re.compile(r"不能只看[^。！？\n]{0,40}"),
    re.compile(r"没有(?:替代|取代|推翻)"),
)

LEFT_BRANCH_PATTERNS = (
    re.compile(r"(?:^|[。！？]\s*)在[^，。！？\n]{12,70}(?:以后|之后|之前|以前|过程中|情况下|背景下)，"),
    re.compile(r"(?:^|[。！？]\s*)(?:真正|最终|最后)让[^，。！？\n]{8,70}的，是"),
)

METAPHOR_FIELDS = {
    "温度": ("降温", "升温", "冷却", "余温"),
    "建筑灾害": ("坍塌", "崩塌", "地基", "支柱", "废墟"),
    "仓储租赁": ("仓库", "库房", "入库", "库存"),
    "道路竞赛": ("赛道", "跑道", "岔路", "终点线", "门票"),
    "机器器官": ("齿轮", "引擎", "发动机", "骨架"),
    "海洋航行": ("蓝海", "浪潮", "潮水", "灯塔", "彼岸"),
}


def han_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def line_number(text: str, position: int) -> int:
    return text.count("\n", 0, position) + 1


def excerpt(value: str, width: int = 60) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= width else value[: width - 1] + "…"


def mask_non_prose(text: str) -> str:
    """屏蔽代码、网址和机器元数据，同时保留字符位置与换行。"""

    def mask(match: re.Match[str]) -> str:
        return "".join("\n" if char == "\n" else " " for char in match.group())

    patterns = (
        re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL),
        re.compile(r"```.*?```", re.DOTALL),
        re.compile(r"`[^`\n]*`"),
        re.compile(r"\]\([^\n)]*\)"),
        re.compile(r"https?://[^\s)>]+"),
        re.compile(r"<[^>\n]+>"),
    )
    masked = text
    for pattern in patterns:
        masked = pattern.sub(mask, masked)
    return masked


def non_overlapping_terms(text: str, terms: tuple[str, ...]):
    matches = []
    occupied = []
    for term in sorted(terms, key=len, reverse=True):
        for match in re.finditer(re.escape(term), text):
            start, end = match.span()
            if any(start < old_end and end > old_start for old_start, old_end in occupied):
                continue
            matches.append((start, term))
            occupied.append((start, end))
    return sorted(matches)


def all_matches(text: str, patterns: tuple[re.Pattern[str], ...]):
    matches = []
    for pattern in patterns:
        matches.extend(pattern.finditer(text))
    return sorted(matches, key=lambda match: match.start())


def anaphora_runs(text: str, minimum: int = 3):
    """找出同一句里三个以上小句用同一个开头的排比。"""

    matches = []
    for sentence in re.finditer(r"[^。！？!?\n]+(?:[。！？!?]|$)", text):
        clauses = [
            clause.strip()
            for clause in re.split(r"[，、；,;]", sentence.group())
            if han_count(clause) >= 3
        ]
        if len(clauses) < minimum:
            continue
        run = 1
        for previous, current in zip(clauses, clauses[1:]):
            if previous[:2] == current[:2] and re.match(r"[一-鿿]{2}", current):
                run += 1
                if run >= minimum:
                    matches.append(sentence)
                    break
            else:
                run = 1
    return matches


def sentence_length_cv(text: str):
    """句长变异系数。人写的长短句差距大，模型的句长彼此接近。"""

    lengths = [
        han_count(match.group())
        for match in re.finditer(r"[^。！？!?\n]+[。！？!?]", text)
        if han_count(match.group()) >= 4
    ]
    if len(lengths) < 12:
        return None
    mean = sum(lengths) / len(lengths)
    if mean == 0:
        return None
    variance = sum((value - mean) ** 2 for value in lengths) / len(lengths)
    return (variance ** 0.5) / mean, len(lengths)


def heavy_de_sentences(text: str):
    """找出主干可能被多个"的"压到后面的长句。"""

    matches = []
    pattern = re.compile(r"[^。！？!?\n]+(?:[。！？!?]|$)")
    for match in pattern.finditer(text):
        value = match.group()
        if han_count(value) >= 38 and value.count("的") >= 4:
            matches.append(match)
    return matches


def metaphor_cluster(text: str, distance: int = 800):
    hits = []
    for field, words in METAPHOR_FIELDS.items():
        for word in words:
            for match in re.finditer(re.escape(word), text):
                hits.append((match.start(), field, word))
    hits.sort()
    for index, (start, _, _) in enumerate(hits):
        window = [hit for hit in hits[index:] if hit[0] - start <= distance]
        fields = {hit[1] for hit in window}
        if len(fields) >= 3:
            return window, fields
    return None


def prose_paragraphs(text: str):
    paragraphs = []
    cursor = 0
    for block in re.split(r"\n\s*\n", text):
        position = text.find(block, cursor)
        cursor = max(position + len(block), cursor)
        clean = re.sub(r"[>*_`]", "", block).strip()
        if not clean or clean.startswith(("#", "http", "![", "```")):
            continue
        if re.match(r"^(?:[-+*]|\d+[.、])\s", clean):
            continue
        count = han_count(clean)
        if count < 4:
            continue
        sentences = max(1, len(re.findall(r"[。！？!?]", clean)))
        paragraphs.append((position, clean, count, sentences))
    return paragraphs


def read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")


def colon_label(text: str, start: int) -> str:
    """冒号前紧邻的标签文本，回溯到最近的句末、换行、表格或引用边界。"""

    boundary = -1
    for ch in "。！？\n|>；;":
        pos = text.rfind(ch, 0, start)
        if pos > boundary:
            boundary = pos
    return text[boundary + 1 : start]


def is_structural_colon(text: str, start: int) -> bool:
    """判断冒号是否为「标签：内容」的结构用法，而非「一句话总结：」式抬价。"""

    label = colon_label(text, start)
    if "**" in label:
        return True
    label = label.strip(" \t-*·>|")
    if not label:
        return True
    if len(label) <= 10 and not label.endswith(("是", "说", "讲", "总结", "在于")):
        return True
    return False


def is_structural_dash(text: str, start: int) -> bool:
    """破折号前紧邻加粗标签（**X**——，允许中间夹引号/括号）时视为结构用法。"""

    before = text[max(0, start - 12) : start].rstrip(" \t\"'”）)】」』")
    return before.endswith("**")


def main() -> int:
    parser = argparse.ArgumentParser(description="检查工作文档成稿的硬禁令与模型化形状")
    parser.add_argument("path", help="Markdown 或文本文件路径。使用 - 从标准输入读取")
    args = parser.parse_args()

    try:
        text = read_text(args.path)
    except (OSError, UnicodeError) as error:
        print(f"无法读取稿件。{error}", file=sys.stderr)
        return 2

    prose = mask_non_prose(text)
    total_han = han_count(prose)
    if total_han == 0:
        print("没有检测到汉字。", file=sys.stderr)
        return 2

    failures = []
    warnings = []

    # 冒号和破折号：密集出现说明是作者的结构写法（「标签：内容」「**标签**——解释」），
    # 逐个提示没有意义；只有少量出现时才值得检查是否「一句话总结：」式抬价。
    colons = list(re.finditer(r"[：:]", prose))
    dashes = list(re.finditer(r"[—–]+", prose))

    prompt_colons = []
    if len(colons) <= 20:
        prompt_colons = [m for m in colons if not is_structural_colon(prose, m.start())]
    if prompt_colons:
        lines = "、".join(str(line_number(text, m.start())) for m in prompt_colons[:8])
        warnings.append(
            f"疑似提示性冒号 {len(prompt_colons)} 处，第 {lines} 行。"
            "「一句话总结：」「核心是：」这类抬价用法改写；引出列举、说明或原话的保留。"
        )

    prompt_dashes = []
    if len(dashes) <= 20:
        prompt_dashes = [m for m in dashes if not is_structural_dash(prose, m.start())]
    if prompt_dashes:
        lines = "、".join(str(line_number(text, m.start())) for m in prompt_dashes[:8])
        warnings.append(
            f"疑似提示性破折号 {len(prompt_dashes)} 处，第 {lines} 行。"
            "「**标签**——解释」的结构用法保留，其余确认不是用破折号做提示或抬价。"
        )

    stop_matches = non_overlapping_terms(prose, HARD_STOPS)
    for position, phrase in stop_matches:
        failures.append(f"硬停词，第 {line_number(text, position)} 行，{phrase}")

    jargon_matches = non_overlapping_terms(prose, HARD_JARGON)
    for position, phrase in jargon_matches:
        failures.append(f"黑话，第 {line_number(text, position)} 行，{phrase}")

    road_signs = all_matches(prose, tuple(
        re.compile(rf"(?:^|[。！？!?]\s*){re.escape(phrase)}[^。！？!?\n]{{0,24}}", re.MULTILINE)
        for phrase in ROAD_SIGNS
    ))
    for match in road_signs:
        failures.append(
            f"模型路标，第 {line_number(text, match.start())} 行，"
            f"“{excerpt(match.group().lstrip(ROAD_STRIP_CHARS))}”"
        )

    context_jargon_matches = non_overlapping_terms(prose, CONTEXT_JARGON)
    hard_spans = [(position, position + len(phrase)) for position, phrase in jargon_matches]
    context_jargon_matches = [
        (position, phrase)
        for position, phrase in context_jargon_matches
        if not any(
            position < end and position + len(phrase) > start
            for start, end in hard_spans
        )
    ]
    if context_jargon_matches:
        samples = "、".join(dict.fromkeys(phrase for _, phrase in context_jargon_matches))
        lines = "、".join(
            dict.fromkeys(str(line_number(text, position)) for position, _ in context_jargon_matches[:8])
        )
        warnings.append(
            f"有 {len(context_jargon_matches)} 处词语需要结合语境判断，第 {lines} 行出现 {samples}。"
            "本义准确时保留，用来给普通事情抬价时改写。"
        )

    pivots = all_matches(prose, PIVOT_PATTERNS)
    for match in pivots:
        warnings.append(
            f"翻案句，第 {line_number(text, match.start())} 行，"
            f"“{excerpt(match.group(), 44)}”。正式中文里偶可用，但用来给下文抬价时改成正面陈述。"
        )

    negation_pivots = all_matches(prose, NEGATION_PIVOTS)
    for match in negation_pivots:
        warnings.append(
            f"反面句式，第 {line_number(text, match.start())} 行，"
            f"“{excerpt(match.group(), 44)}”。先否定再陈述，考虑改成正面下判断。"
        )

    anaphoras = anaphora_runs(prose)
    for match in anaphoras[:4]:
        warnings.append(
            f"三连以上同构排比，第 {line_number(text, match.start())} 行，"
            f"“{excerpt(match.group(), 44)}”。分点列举合法，正文里同构堆砌时留两项、第三项换说法。"
        )

    lyric_matches = non_overlapping_terms(prose, LYRIC_WORDS)
    if len(lyric_matches) >= 2:
        samples = "、".join(dict.fromkeys(term for _, term in lyric_matches))
        warnings.append(
            f"模型偏爱的抒情词 {len(lyric_matches)} 处。{samples}。写具体事物时保留，给抽象概念穿衣服时删掉。"
        )

    nominalizations = all_matches(prose, NOMINALIZATION_PATTERNS)
    for match in nominalizations[:4]:
        warnings.append(
            f"名词化句式，第 {line_number(text, match.start())} 行，"
            f"“{excerpt(match.group(), 36)}”。还原成直接的动词。"
        )

    conjunction_hits = non_overlapping_terms(prose, CONJUNCTIONS)
    if total_han >= 600 and len(conjunction_hits) * 1000 / total_han > 7:
        samples = "、".join(
            f"{term} {count} 次"
            for term, count in collections.Counter(term for _, term in conjunction_hits).most_common(4)
        )
        warnings.append(
            f"连词密度偏高，每千字 {len(conjunction_hits) * 1000 // total_han} 个。{samples}。"
            "中文小句靠语序和事理相接，删掉一半试试。"
        )

    cv_result = sentence_length_cv(prose)
    if cv_result and cv_result[0] < 0.42:
        warnings.append(
            f"全文 {cv_result[1]} 个句子长度过于接近（变异系数 {cv_result[0]:.2f}）。"
            "放开几句，压短几句，让长短有差距。"
        )

    marker_matches = non_overlapping_terms(prose, SOFT_MARKERS)
    marker_limit = max(2, total_han // 900)
    if len(marker_matches) > marker_limit:
        samples = "、".join(dict.fromkeys(term for _, term in marker_matches))
        warnings.append(
            f"洞察路标共 {len(marker_matches)} 处，当前提醒线为 {marker_limit} 处。重点检查 {samples}。"
        )

    left_branches = all_matches(prose, LEFT_BRANCH_PATTERNS)
    left_limit = max(2, total_han // 1200)
    if len(left_branches) > left_limit:
        samples = "；".join(
            f"第 {line_number(text, match.start())} 行“{excerpt(match.group(), 44)}”"
            for match in left_branches[:4]
        )
        warnings.append(f"长前置成分共 {len(left_branches)} 处，可能让主干来得太晚。{samples}")

    dense_de = heavy_de_sentences(prose)
    dense_de_limit = max(1, total_han // 1500)
    if len(dense_de) > dense_de_limit:
        samples = "；".join(
            f"第 {line_number(text, match.start())} 行“{excerpt(match.group(), 44)}”"
            for match in dense_de[:4]
        )
        warnings.append(f"有 {len(dense_de)} 个长句包含四个以上的“的”，可能要先交代人和动作。{samples}")

    metaphors = metaphor_cluster(prose)
    if metaphors:
        window, fields = metaphors
        samples = "、".join(dict.fromkeys(hit[2] for hit in window))
        warnings.append(
            f"八百字内出现 {len(fields)} 套借喻（{ '、'.join(sorted(fields))}），例词有 {samples}。"
            "报告里借喻多用来抬价，本义清楚就还原。"
        )

    paragraphs = prose_paragraphs(prose)
    if len(paragraphs) >= 10:
        one_sentence = sum(p[3] <= 1 for p in paragraphs)
        ratio = one_sentence / len(paragraphs)
        if ratio >= 0.75:
            warnings.append(f"可识别段落中有 {ratio:.0%} 只有一句话，可能形成统一的短段鼓点。")

    print(f"汉字数 {total_han}")
    print(
        f"翻案句 {len(pivots)}，反面句式 {len(negation_pivots)}，同构排比 {len(anaphoras)}，名词化 {len(nominalizations)}，"
        f"黑话 {len(jargon_matches)}，硬停词 {len(stop_matches)}，模型路标 {len(road_signs)}，"
        f"需辨语境词 {len(context_jargon_matches)}，提示性冒号 {len(prompt_colons)}，提示性破折号 {len(prompt_dashes)}，"
        f"洞察路标 {len(marker_matches)}，长前置成分 {len(left_branches)}，重定语句 {len(dense_de)}"
    )

    if failures:
        print("\n需要修改")
        for item in failures:
            print(f"- {item}")

    if warnings:
        print("\n需要人工判断")
        for item in warnings:
            print(f"- {item}")

    if not failures and not warnings:
        print("\n未发现这份检查器覆盖的问题。")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
