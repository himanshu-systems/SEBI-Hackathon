"""Where each paragraph of a schedule stands: item 10 (F) (d) (i).

A schedule nests lists inside lists, and every list starts again at 1, a or i. Schedule VI of the ICDR has a dozen
paragraphs numbered (3) and only one of them is item 3. A citation has to name the right one, so the numbers are read
together: each may go on with one of the lists that are open, or begin a list inside them, and the reading that needs
the fewest irregularities from beginning to end is the one taken.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_NUMBER = r"\d{1,2}[A-Z]?|[a-z]{1,2}|[ivxl]{1,6}|[A-Z]{1,2}|[IVXL]{1,5}"
_MARK = re.compile(rf"^[\s\"“'‘{{\[]{{0,2}}(?:\((?P<both>{_NUMBER})\)|(?P<right>{_NUMBER})(?P<end>[.)])(?=\s|[A-Z(]|(?<=[ivx]{{2}}\.)[a-z]{{3}})|"
                   r"(?P<bare>\d{1,2})(?=\s+\([a-z]\)))")
_ROW = re.compile(r"^\W{0,2}(\d{1,2})\s+(?=[A-Z][a-z])")            # "2 Summary of the industry", in bold: a row of a printed table
_ALSO = re.compile(rf"^\s*\((?P<both>{_NUMBER})\)")         # "15 (a) (i) Schedule of analysts…" opens three lists at once
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50}
_EXPLAINS = re.compile(r"^\W*Explanation\b\s*(?:\(?([0-9]{1,2}|[IVX]{1,4})\b)?")
_CELLS = re.compile(r"●%?\s+●")                             # "1. Promoter 1 ● ●% ●": a row to be filled in, not an item
_SAID_AFTER = re.compile(r"^\W*(?:signed|place|date|dear|sub|for name of|we (?:also )?enclose)\b", re.I)     # around a letter's list
_NO_TITLE = re.compile(r"^\W*(?:see regulation|s(?:r|l)?\. |no\. |total\b|particulars\b|options\b)", re.I)
KEEP = 60               # readings followed at the same time


@dataclass(frozen=True)
class Step:
    """One level of the numbering: the list it belongs to, and which item of it."""
    kind: str           # "1" | "A" | "a" | "i" | "I", "#" for a heading without a number, "x" for an Explanation
    style: str          # "()" | ")" | "." | ""
    order: tuple        # (7, ""): the 7th; (4, "a"): "(da)", put in after the 4th
    label: str


Place = tuple[Step, ...]


def _roman(s: str) -> int:
    total = 0
    for c, after in zip(s, s[1:] + " "):
        total += -_ROMAN[c] if _ROMAN.get(after, 0) > _ROMAN[c] else _ROMAN[c]
    return total if s == _written(total) else 0


def _written(n: int) -> str:
    out = ""
    for value, sign in ((50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + sign, n - value
    return out


def _can_be(label: str, style: str) -> list[Step]:
    if label[0].isdigit():
        n = re.match(r"\d+", label)[0]
        return [Step("1", style, (int(n), label[len(n):]), label)]
    small, out = label.lower(), []
    if set(small) <= set(_ROMAN) and (n := _roman(small)):
        out.append(Step("i" if label.islower() else "I", style, (n, ""), label))
    kind = "a" if label.islower() else "A"
    if len(label) == 1:
        out.append(Step(kind, style, (ord(small) - 96, ""), label))
    elif len(label) == 2:
        if small[0] == small[1] or small[0] == "a":     # aa follows z, and so does ab
            out.append(Step(kind, style, (26 + ord(small[1]) - 96 if small[0] == "a" else 26 + ord(small[0]) - 96, ""), label))
        out.append(Step(kind, style, (ord(small[0]) - 96, small[1]), label))
    return out


def numbers(text: str, bold: bool = False) -> list[list[Step]]:
    """The numbers a paragraph opens with, each with what it can be: "(i)" is the first roman one or the ninth letter."""
    if bold and (m := _ROW.match(text)):
        return [_can_be(m[1], "")]
    m = _MARK.match(text)
    if not m or _CELLS.search(text) or text[m.end():].lstrip().startswith("%"):
        return []
    out = [_can_be(m["both"] or m["right"] or m["bare"], "()" if m["both"] else m["end"] or "")]
    while m := _ALSO.match(text := text[m.end():]):
        out.append(_can_be(m["both"], "()"))
    return out


def _next(open_: Place, step: Step, bold: bool, title: str) -> list[tuple[float, Place]]:
    """Every place where this number can stand, with what the reading costs. ``title`` is a heading without a number
    that came before it: a list under it may have nothing to do with the lists above."""
    out = []
    title = title if open_ else ""
    for i, level in enumerate(open_):
        if level.kind != step.kind:
            continue
        (was, more), (now, extra) = level.order, step.order
        if now == was + 1 and not extra:
            cost = 0.0
        elif now == was and extra > more:               # (da) after (d)
            cost = 0.1
        elif was + 1 < now <= was + 5:                  # items left out
            cost = 1.0 + 0.3 * (now - was)
        elif now == 1 and not extra:                    # the list is over and another begins in its place
            cost = 0.9 if title else 2.2
        else:
            continue
        out.append((cost + 0.12 * (len(open_) - 1 - i) + (0 if level.style == step.style else 0.7), (*open_[:i], step)))
    first = step.order[0] == 1 and not step.order[1]
    odd = 0.0 if first else 2.2 + 0.3 * min(step.order[0], 10)
    alike = 0.8 if open_ and open_[-1].kind == step.kind else 0.0       # a list straight inside one that is numbered alike
    if len(open_) < 9:
        out.append((odd + alike + (0.9 if title else 0.4), (*open_, step)))
    if title:
        out.append((odd + 0.7, (Step("#", "", (0, ""), title), step)))
    elif bold and not first:
        out.append((odd, (step,)))
    return out


def outline(paras: list[tuple[str, bool]]) -> list[Place]:
    """The place of each paragraph, given as (text, whether it is bold). One without a number stands where the number
    before it does, or under the heading before it if a new list begins there."""
    kept: list[tuple[float, Place, tuple | None]] = [(0.0, (), None)]       # cost, open lists, how we got here
    title = ""
    for text, bold in paras:
        marks = numbers(text, bold)
        if not marks and bold:
            title = heading(text)
        for n, may in enumerate(marks):
            found: dict[Place, tuple] = {}
            for cost, open_, back in kept:
                ways = [w for step in may for w in _next(open_, step, bold, title if n == 0 else "")]
                if n == 0:
                    ways.append((3.2, open_))           # "S. No." is no number at all
                for more, now in ways:
                    if now not in found or cost + more < found[now][0]:
                        found[now] = (cost + more, now, back)
            kept = sorted(found.values(), key=lambda x: x[0])[:KEEP]
        kept = [(cost, open_, (open_, back)) for cost, open_, back in kept]
        title = "" if marks else title
    out, back = [], kept[0][2]
    while back:
        out.append(back[0])
        back = back[1]
    return _under_headings(_explained(_lifted(out[::-1], paras), paras), paras)


def heading(text: str) -> str:
    """What a line in bold calls the text below it, or "" for the heads of a table and for what a letter ends with."""
    text = re.sub(r"\s+", " ", text).strip(" :.*–-“\"")
    if _SAID_AFTER.match(text) or _NO_TITLE.match(text) or _CELLS.search(text):
        return ""
    text = re.sub(r"^(?:[\d.,%₹-]+ )+", "", text)          # figures of a table printed on the same line
    if len(text) > 45 and (m := re.search(r"(?<=\w\w):|\. ", text)) and " " in text[:m.start()]:
        text = text[:m.start()]                             # "LIABILITY OF THE MEMBERS: Limited by shares. AMOUNT OF …"
    text = text if len(text) <= 70 else text[:70].rsplit(" ", 1)[0] + "…"
    return text if re.search(r"[A-Za-z]{3}", text) and not re.search(r"[%_]|\d.*\d.*\d.*\d.*\d", text) else ""


def _lifted(places: list[Place], paras: list[tuple[str, bool]]) -> list[Place]:
    """Instructions numbered (a) to (c), a paragraph, and then item (1): the items are not part of instruction (c)."""
    last = next((p for p in reversed(places) if p), ())
    root = last[:2] if last and last[0].kind == "#" else last[:1]
    if not root or root[-1].kind not in "ai":
        return places
    n = len(root)
    first = next(i for i, p in enumerate(places) if p[:n] == root)
    for i in range(first + 2, len(places)):
        p = places[i]
        if len(p) == n + 1 and p[n].kind == "1" and p[n].order[0] == 1 and places[i - 1] == root and numbers(*paras[i]):
            return places[:i] + [p[n:] for p in places[i:]]
    return places


def _explained(places: list[Place], paras: list[tuple[str, bool]]) -> list[Place]:
    """An Explanation after the last item of a list explains what the list belongs to, not that item. It belongs to the
    item that the next number follows on: "20. … (i) … (v) … Explanation …" and then "21." explains item 20."""
    out = list(places)
    for i, (text, _) in enumerate(paras):
        if not (m := _EXPLAINS.match(text)):
            continue
        at, end = places[i], i + 1
        while end < len(places) and len(places[end]) >= len(at) and places[end][:len(at)] == at:
            end += 1                                        # its own list, and what else stands there
        after = places[end] if end < len(places) else ()
        same = next((n for n, (a, b) in enumerate(zip(at, after)) if a != b), min(len(at), len(after)))
        of = at[:same + 1] if after else ()
        this = Step("x", "", (0, ""), f"Explanation {m[1] or ''}".strip())
        for k in range(i, end):
            if k > i and _EXPLAINS.match(paras[k][0]):
                break
            out[k] = (*of, this, *places[k][len(at):])
    return out


def _under_headings(places: list[Place], paras: list[tuple[str, bool]]) -> list[Place]:
    """Text between a heading and the new list below it stands under that heading, not in the list above. So does what
    follows a heading after the last number: no list goes on there."""
    out = list(places)
    marked = [bool(numbers(*p)) for p in paras]
    ends = [i for i in range(1, len(places)) if marked[i] and places[i] and places[i][0].kind == "#" and places[i - 1][:1] != places[i][:1]]
    for i in [*ends, len(places)]:
        j = i - 1
        while j >= 0 and not marked[j]:
            j -= 1
        at = places[j] if j >= 0 else ()
        for k in range(j + 1, i):
            text, bold = paras[k]
            if j >= 0 and (_SAID_AFTER.match(text) or bold and heading(text)):
                at = (Step("#", "", (0, ""), heading(text)),) if heading(text) else ()
            out[k] = at
    return out


def path(place: Place) -> str:
    """"item 10(F)(d)"; "“Exit price”, item (a)" for a list under a heading without a number; "item A(20), Explanation"."""
    names, steps = [], []
    for s in [*place, None]:
        if s and s.kind not in "#x":
            steps.append(s)
            continue
        if steps:
            plain = steps[0].kind in "1A" and not names
            listed = "".join(f"({x.label})" for x in steps[1:])
            names.append("item " + (steps[0].label if plain else f"({steps[0].label})") + listed)
            steps = []
        if s:
            names.append(f"“{s.label}”" if s.kind == "#" else s.label)
    return ", ".join(names)
