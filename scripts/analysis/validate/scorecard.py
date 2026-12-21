"""The report's one scorecard: read its sub-scores, compute the composite.

The 2026-11-14 review (``docs/REPORT_REVIEW.md`` F9, F10, T8) found three
scorecards in a fundamental report with different scores for similar items
and no formula for the total, and no score, rating or signal in either
report's front matter. Each report now has one scorecard table. The model
gives the sub-scores, which are its judgement; the composite is their
arithmetic mean, which is arithmetic, so it is computed here, written back
over whatever the model printed, and recorded in the front matter.

Pure stdlib: ``pipeline.py`` calls it after generation and stage-1 QA reads
the same parsers.
"""

from __future__ import annotations

import re

# Sub-score labels in table order, and the decimals of the composite.
FUNDAMENTAL = {"labels": ("成長性", "獲利能力", "財務健康", "估值", "護城河", "管理層與資本配置"),
               "scale": 10, "digits": 1, "chapter": 1}
TECHNICAL = {"labels": ("趨勢強度", "動能指標", "支撐穩定度", "成交量配合", "形態完整度", "均線排列"),
             "scale": 100, "digits": 0, "chapter": 1}
TOTAL_RE = re.compile(r"綜合評分|綜合總分")
# A line elsewhere in the report that restates the composite.
MENTION_RE = re.compile(r"綜合評分|綜合總分|投資評分|依評分|總分")

# Technical signal thresholds: the prompt's strategy routing.
BULLISH_AT, BEARISH_AT = 60, 40

# Rule 20's ratings, worst to best.
RATING_ORDER = ("賣出", "減碼", "持有", "買入", "強烈買入")
_RATING_WORD = re.compile("|".join(sorted(RATING_ORDER, key=len, reverse=True)))

# A clause that declines to rate: "不能…給出買入評級" (ANT 2026-12-19) names a
# rating only to refuse it. A clause ends at a comma, a full stop, a colon or a
# table cell, so "雖然無法量化 TAM，評級：買入" still rates. A negation only
# refuses the rating when it is aimed at it: the word is used as a noun
# ("給出買入評級", "買入／賣出評級") or follows the negation directly
# ("並非買入", "不給買入", "不是以「持有」取代" in CRWV 2026-12-04).
# "因無法量化 TAM 而保守給予持有" rates 持有.
_NEGATION = re.compile(r"不能|不給|無法|暫不|不宜|不予|不作|未能|並非|不是|而非")
_CLAUSE_END = re.compile(r"[，,。；;：:|｜]")
_AS_NOUN = re.compile(r"^(?:[／/、]\s*(?:強烈買入|買入|持有|減碼|賣出))*\s*\**\s*評級")
_RIGHT_AFTER = re.compile(r"(?:" + _NEGATION.pattern + r")\s*(?:以|用)?\s*(?:給出|給予|給|評為|列為|為|是)?\s*[「『\"“]?\s*\**\s*$")
# "評級：N/A", "正式評級均為 N/A", "評級為 N/A（無法計算）", with no rating word
# in between: "評級：買入（信心 N/A）" rates 買入.
_RATING_NA = re.compile(r"評級(?:(?!強烈買入|買入|持有|減碼|賣出)[^，,。；;|｜]){0,8}?N/?A", re.I)

_NUM = r"(\d{1,3}(?:\.\d+)?)"


def chapter(text: str, n: int) -> str:
    m = re.search(rf"^## {n}\..*?(?=^## \d+\.|\Z)", text, re.S | re.M)
    return m.group(0) if m else ""


def _score_in(line: str, label: str, scale: int) -> "float | None":
    """The score a line gives for ``label``: the first table cell after the
    label that is a bare number (optionally ``/scale``), or, outside a table,
    the first ``N/scale``."""
    rest = line.split(label, 1)[1]
    if "|" in rest:
        for cell in rest.split("|")[1:]:
            m = re.fullmatch(rf"\**\s*{_NUM}\s*(?:/\s*{scale})?\s*\**", cell.strip())
            if m:
                return float(m.group(1))
        return None
    m = re.search(rf"{_NUM}\s*/\s*{scale}\b", rest)
    return float(m.group(1)) if m else None


def _round_half_up(value: float, digits: int) -> "float | int":
    """Half rounds up (42.5 → 43), as a reader with a calculator expects;
    ``round()`` would give 42. Sub-scores are small decimals, so the 1e-9
    absorbs binary noise without moving a real half."""
    scaled = int(value * 10 ** digits + 0.5 + 1e-9)
    return scaled / 10 ** digits if digits else scaled


def _card(text: str, spec: dict) -> str:
    """The scorecard itself: the table in the spec's chapter that names the
    most sub-scores (at least half), so a score quoted in another table of the
    chapter is not read as a sub-score. Without such a table (an older report
    drew the card as an ASCII box) the whole chapter is searched."""
    body = chapter(text, spec["chapter"])
    best, hits = body, 0
    for table in re.findall(r"(?:^\|.*\n?)+", body, re.M):
        n = sum(1 for label in spec["labels"] if label in table)
        if n > hits:
            best, hits = table, n
    return best if hits * 2 >= len(spec["labels"]) else body


def read(text: str, spec: dict) -> dict:
    """``{"scores": {label: score}, "stated": composite or None, "total": mean
    or None}`` from the report's scorecard.

    ``total`` is None unless every sub-score was found and is within the scale:
    a mean of five of six would be a different quantity from the one defined.
    """
    scores, stated = {}, None
    for line in _card(text, spec).splitlines():
        if stated is None and TOTAL_RE.search(line):
            stated = _score_in(line, TOTAL_RE.search(line).group(0), spec["scale"])
            continue
        for label in spec["labels"]:
            if label not in scores and label in line:
                value = _score_in(line, label, spec["scale"])
                if value is not None and 0 <= value <= spec["scale"]:
                    scores[label] = value
                break
    total = None
    if len(scores) == len(spec["labels"]):
        total = _round_half_up(sum(scores.values()) / len(scores), spec["digits"])
    return {"scores": scores, "stated": stated, "total": total}


def _fmt(value: float, digits: int) -> str:
    return f"{value:.{digits}f}"


def fix(text: str, spec: dict) -> "tuple[str, dict]":
    """Write the computed composite over the stated one: on every 綜合評分 row
    that states it (the scorecard's own, and a dashboard row that repeats it
    before or after the card), and wherever else a line restates it as
    ``N/scale`` or ``N 分``.
    Returns the report and the :func:`read` result with ``"corrected": bool``.

    Only a number in one of those forms is touched, so another figure on the
    same line that happens to equal the old composite is left alone.
    """
    result = read(text, spec)
    result["corrected"] = False
    total, stated = result["total"], result["stated"]
    if total is None or stated is None or abs(total - stated) < 10 ** -spec["digits"] / 2:
        return text, result
    new = _fmt(total, spec["digits"])
    digits = _fmt(stated, spec["digits"]).split(".")
    # The stated figure as the model may have printed it: "7", "7.0", "7.20".
    old = re.escape(digits[0]) + (rf"(?:\.{digits[1]}0*)" + ("?" if set(digits[1]) == {"0"} else "")
                                  if len(digits) > 1 else r"(?:\.0+)?")
    bare = re.compile(rf"(?<![\d.]){old}(?![\d.])")
    scaled = re.compile(rf"(?<![\d.]){old}(?=\s*(?:/\s*{spec['scale']}\b|分))")
    out = []
    for line in text.splitlines(keepends=True):
        label = TOTAL_RE.search(line)
        # Not "the first such row": a dashboard row above the card would take
        # the correction and leave the card's own total as the model wrote it.
        if label and _score_in(line, label.group(0), spec["scale"]) == stated:
            head, tail = line.split(label.group(0), 1)
            line = head + label.group(0) + bare.sub(new, tail, count=1)
        elif MENTION_RE.search(line):
            line = scaled.sub(new, line)
        out.append(line)
    fixed = "".join(out)
    result["corrected"] = fixed != text
    return fixed, result


def signal(score: "float | None") -> "str | None":
    """``bullish`` / ``neutral`` / ``bearish`` from a technical composite, by
    the thresholds the prompt routes its main strategy on."""
    if score is None:
        return None
    return "bullish" if score >= BULLISH_AT else "bearish" if score <= BEARISH_AT else "neutral"


def _negated(line: str, start: int, end: int) -> bool:
    """Whether the rating word at ``line[start:end]`` is refused: its clause
    holds a negation, and the word is either named as a rating ("買入評級") or
    comes straight after the negation ("並非買入")."""
    clause = _CLAUSE_END.split(line[:start])[-1]
    if not _NEGATION.search(clause):
        return False
    return bool(_AS_NOUN.match(line[end:]) or _RIGHT_AFTER.search(clause))


def stated_rating(text: str) -> "str | None":
    """The rating the executive summary gives: the rating word on the first
    chapter-1 line that says 評級. On a line that adjusts it ("依 MOS 應為 X，
    調整為 Y") the adjusted one is taken.

    A line that negates any rating word ("不能…給出買入評級") or says the
    rating is N/A is discussing why there is no rating, so it gives none. The
    whole line is skipped, not just the negated word: SPCX 2026-12-01 negated
    買入／賣出 on a line where 持有 was the verb "holds" ("公司持有 $50.64B").
    This can only remove a rating the old rule read, never add one."""
    for line in chapter(text, 1).splitlines():
        if "評級" not in line or "評級門檻" in line:
            continue
        adjusted = re.search(r"調整為\s*\**\s*(" + _RATING_WORD.pattern + ")", line)
        if adjusted:
            return adjusted.group(1)
        if _RATING_NA.search(line):
            continue
        found = list(_RATING_WORD.finditer(line))
        if any(_negated(line, m.start(), m.end()) for m in found):
            continue
        words = [m.group(0) for m in found]
        # "強烈買入/買入/持有/減碼/賣出" is the template's own list, not a rating.
        if words and len(set(words)) == 1:
            return words[0]
    return None


def rating_gap(stated: "str | None", computed: "str | None") -> "int | None":
    """How many notches the report's rating is from the computed one (positive
    = more bullish), or None when either is not one of rule 20's five."""
    if stated not in RATING_ORDER or computed not in RATING_ORDER:
        return None
    return RATING_ORDER.index(stated) - RATING_ORDER.index(computed)


__all__ = ["FUNDAMENTAL", "TECHNICAL", "read", "fix", "signal", "stated_rating",
           "rating_gap", "RATING_ORDER", "BULLISH_AT", "BEARISH_AT"]
