"""What 首页 and the project page list: 事项, steps waiting on the user and dated steps.

Everything comes from this workspace's own files, so a fresh installation needs nothing else:

- a project's 事项 are the table under `## 事项` in its project card, and `## 想做成什么` says what it is for;
- a task card names its 事项 in the optional `matter` field;
- a line of an open card's 下一步 starting with 我： waits on the user; one that starts with a date
  (`2027-01-05` or `1 月 5 日前`, after 我： or AI：if present) is a 近期待办.

English workspaces write the same things as `## Workstreams`, `## What It Should Become`, `Me:` and `Jan 5`.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from . import language as lang

NEAR_DAYS = 7
MATTER_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
COLUMNS = {"编号": "id", "事项": "name", "时间": "when", "责任": "duty", "做完是": "goal", "办完": "closed",
           "id": "id", "workstream": "name", "when": "when", "area": "duty", "done when": "goal", "closed": "closed"}
_BULLET = re.compile(r"^(?:[-*+]|\d+[.、])\s+")
_OWNER = re.compile(r"^(我|me|ai)\s*[：:]\s*", re.I)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_ZH_DAY = re.compile(r"^(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]")
_EN_DAY = re.compile(r"^(?:by\s+|on\s+)?(" + "|".join(_MONTHS) + r")[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)(?:,?\s+(\d{4}))?", re.I)
_AFTER_DAY = re.compile(r"^\s*(\d{1,2}:\d{2})?\s*(?:之前|以前|前)?\s*[，,：:]?\s*")


def sections(markdown: str) -> dict[str, str]:
    """A project card's level-two sections by their internal (Chinese) names."""
    parts = re.split(r"(?m)^##\s+(.+?)\s*$", str(markdown or ""))
    return {lang.EN.internal(parts[index]): parts[index + 1].strip() for index in range(1, len(parts) - 1, 2)}


def matters(overview: str) -> list[dict[str, str]]:
    """The 事项 of one project card, in its own order; rows without a usable ID or name are skipped."""
    rows = [[cell.strip().replace("`", "") for cell in line.strip().strip("|").split("|")]
            for line in sections(overview).get("事项", "").splitlines() if line.strip().startswith("|")]
    if len(rows) < 3:
        return []
    keys = [COLUMNS.get(cell.casefold(), "") for cell in rows[0]]
    found: list[dict[str, str]] = []
    for row in rows[2:]:
        item = dict.fromkeys(("id", "name", "when", "duty", "goal", "closed"), "")
        item.update({key: value for key, value in zip(keys, row) if key})
        if MATTER_ID.fullmatch(item["id"]) and item["name"] and item["id"] not in {known["id"] for known in found}:
            found.append(item)
    return found


def aim(overview: str) -> str:
    return " ".join(sections(overview).get("想做成什么", "").split())


def plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", str(text or ""))
    return " ".join(text.replace("`", "").replace("**", "").split())


def _day(text: str, written: date) -> tuple[date, str] | None:
    """The date a step opens with and the rest of it; a date without a year is the one nearest after the card's update."""
    for pattern, order in ((_ISO, "ymd"), (_ZH_DAY, "ymd"), (_EN_DAY, "mdy")):
        match = pattern.match(text)
        if not match:
            continue
        first, second, third = match.groups()
        year, month, day = (first, second, third) if order == "ymd" else (third, _MONTHS.index(first[:3].lower()) + 1, second)
        try:
            if year:
                return date(int(year), int(month), int(day)), text[match.end():]
            found = date(written.year, int(month), int(day))
            # "1 月 5 日" written in December means next year; one a few weeks back is simply overdue.
            if (written - found).days > 180:
                found = date(written.year + 1, int(month), int(day))
            return found, text[match.end():]
        except ValueError:
            return None
    return None


def steps(task: dict) -> list[dict]:
    """An open card's 下一步, one item per top-level line: {owner: me | ai | "", text, day, clock}."""
    if task.get("status") == "completed":
        return []
    try:
        written = datetime.fromisoformat(str(task.get("updated_at") or "")).date()
    except ValueError:
        written = date.today()
    found = []
    for line in str(task.get("next") or "").splitlines():
        if not line.strip() or line[0].isspace():
            continue  # an indented line continues the item above
        text = plain(_BULLET.sub("", line))
        owner = _OWNER.match(text)
        text = text[owner.end():] if owner else text
        dated, clock = _day(text, written), ""
        if dated:
            rest = _AFTER_DAY.match(dated[1])
            clock, text = rest.group(1) or "", dated[1][rest.end():].strip()
        if text:
            found.append({"owner": "" if not owner else "ai" if owner.group(1).lower() == "ai" else "me",
                          "text": text, "day": dated[0] if dated else None, "clock": clock})
    return found


def asks(task: dict) -> list[str]:
    """Undated steps waiting on the user; dated ones are listed by day as 近期待办 instead."""
    return [step["text"] for step in steps(task) if step["owner"] == "me" and not step["day"]]


def todos(tasks: list[dict], today: date) -> list[dict]:
    """Dated steps of open cards, earliest first; bucket is overdue, today, near or later."""
    found = []
    for task in tasks:
        for step in steps(task):
            day = step["day"]
            if day:
                bucket = "overdue" if day < today else "today" if day == today else "near" if day <= today + timedelta(days=NEAR_DAYS) else "later"
                found.append({**step, "task": task, "bucket": bucket})
    return sorted(found, key=lambda item: (item["day"], item["clock"].zfill(5) if item["clock"] else "99", item["task"]["id"]))
