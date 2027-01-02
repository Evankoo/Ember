"""日报 and 周报: what changed in a day or a week, counted from the task cards. Read-only.

- completed: `completed_at` falls in the period. Cards closed before 0.31.0 have no such field and
  count by their last update instead; the report says how many did.
- updated: the card was last updated, or has an execution-log entry, in the period and is neither new nor completed in it.
- draft: a card touched in the period whose files the user had not confirmed by its end.
- final: a delivery task completed in the period. Tasks closed undelivered are counted apart.

What waits on the user describes the present, so only the latest report or an unfinished period lists it.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
import re

from . import board
from .store import _ZONE, WorkspaceError

DAILY_LIMIT, PROJECT_LIMIT = 5, 8
_WEEK = re.compile(r"(\d{4})-W(\d{2})")

# Kept here rather than in the page catalog, whose patterns are matched against arbitrary interface text.
ZH = {
    "daily": "# 余烬日报｜{period}", "weekly": "# 余烬周报｜{period}（{first} 至 {last}）",
    "so_far": "（截至 {clock}，还没结束）", "nothing": "{span} 没有任务变化。",
    "created": "新建 {n}", "updated": "更新 {n}", "completed": "完成 {n}", "undelivered": "不做 {n}",
    "draft": "草稿 {n}", "final": "正式交付 {n}", "comma": "、", "semicolon": "；", "stop": "。", "colon": "：",
    "in_project": "{title}（{project}）", "span": "{first} 至 {last}",
    "h_completed": "完成", "h_undelivered": "不做了", "h_created": "新建", "h_updated": "更新",
    "h_projects": "各项目进展", "h_long": "长期任务", "h_drafts": "等你确认的草稿", "h_asks": "等你定",
    "h_todos": "近期待办", "h_held": "需要关注", "h_notes": "说明",
    "more": "另有 {n} 项未列", "records": "{title}：这一周有 {n} 条记录", "silent": "{title}：这一周没有新记录，最近更新 {day}",
    "waiting_user": "等你处理", "blocked": "受阻", "overdue": "已过期",
    "organize": "要逐项确认或收口，对 AI 说“做周整理”。",
    "estimated": "{n} 项是旧版本关闭的，没有记完成时间，按最后更新时间算。",
}
EN = {
    "daily": "# Ember Daily Report | {period}", "weekly": "# Ember Weekly Report | {period} ({first} to {last})",
    "so_far": " (as of {clock}, not over yet)", "nothing": "{span}: no task changes.",
    "created": "new {n}", "updated": "updated {n}", "completed": "completed {n}", "undelivered": "dropped {n}",
    "draft": "drafts {n}", "final": "final deliverables {n}", "comma": ", ", "semicolon": "; ", "stop": ".", "colon": ": ",
    "in_project": "{title} ({project})", "span": "{first} to {last}",
    "h_completed": "Completed", "h_undelivered": "Dropped", "h_created": "New", "h_updated": "Updated",
    "h_projects": "Progress by Project", "h_long": "Long-term Tasks", "h_drafts": "Drafts to Confirm", "h_asks": "Needs You",
    "h_todos": "Coming Up", "h_held": "Needs Attention", "h_notes": "Notes",
    "more": "{n} more not listed", "records": "{title}: {n} log entries this week", "silent": "{title}: no new entries this week, last updated {day}",
    "waiting_user": "waiting for you", "blocked": "blocked", "overdue": "overdue",
    "organize": "To confirm or close them one by one, tell your AI “do the weekly review”.",
    "estimated": "{n} closed by an older version without a completion time; counted by last update.",
}


def _period(kind: str, value: str, now: datetime) -> tuple[str, date, date, bool]:
    """(name, first day, last day, latest) of the requested period; empty means the last complete one."""
    today = now.date()
    if kind == "daily":
        latest = today - timedelta(days=1)
        try:
            first = datetime.strptime(value, "%Y-%m-%d").date() if value else latest
        except ValueError:
            raise WorkspaceError("日期应写成 YYYY-MM-DD。") from None
        last, name = first, first.isoformat()
    else:
        latest = today - timedelta(days=today.weekday() + 7)
        first = latest
        if value:
            match = _WEEK.fullmatch(value)
            try:
                first = date.fromisocalendar(int(match[1]), int(match[2]), 1) if match else None
            except ValueError:
                first = None
            if first is None:
                raise WorkspaceError("周应写成 YYYY-Www，例如 2027-W01。")
        last = first + timedelta(days=6)
        year, week, _ = first.isocalendar()
        name = f"{year}-W{week:02d}"
    if first > today:
        raise WorkspaceError("还没到这个日期，不能生成报告。")
    return name, first, last, first >= latest


def _moment(value) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value or "").strip())
    except ValueError:
        return None
    return moment.replace(tzinfo=_ZONE) if moment.tzinfo is None else moment.astimezone(_ZONE)


def build(workspace, kind: str, value: str = "", *, now: datetime | None = None) -> dict:
    """The counted facts of one report; `render` turns them into text."""
    now = (now or datetime.now(_ZONE)).astimezone(_ZONE)
    name, first, last, latest = _period(kind, value, now)
    start = datetime.combine(first, time.min, tzinfo=_ZONE)
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=_ZONE)

    def inside(stamp) -> bool:
        moment = _moment(stamp)
        return moment is not None and start <= moment < end

    state = workspace.snapshot()
    names = {project["id"]: project["name"] for project in state["projects"]}
    groups = {key: [] for key in ("created", "updated", "completed", "undelivered", "draft", "final")}
    long_term, drafts, asks, held, estimated = [], [], [], [], 0
    for task in sorted(state["tasks"], key=lambda task: (task["updated_at"], task["id"]), reverse=True):
        closed = task["status"] == "completed"
        item = {"id": task["id"], "title": task["title"], "project": task["project"],
                "project_name": names.get(task["project"]) or workspace._w("独立任务")}
        # Only a card's own record says when it closed; the last update is the nearest evidence an older card has.
        closed_at = (task["completed_at"] or task["updated_at"]) if closed else ""
        records = sum(inside(log["date"]) for log in task["logs"])
        done, new = closed and inside(closed_at), inside(task["created_at"])
        touched = done or new or records > 0 or inside(task["updated_at"])
        if done:
            groups["undelivered" if task["closed_undelivered"] else "completed"].append(item)
            estimated += not task["completed_at"]
            if task["artifact_mode"] == "delivery" and not task["closed_undelivered"]:
                groups["final"].append(item)
        if new:
            groups["created"].append(item)
        if touched and not done and not new:
            groups["updated"].append(item)
        if touched and task["outputs"] and (not closed or _moment(closed_at) >= end):
            groups["draft"].append(item)
        if closed:
            continue
        if task["long_term"]:
            long_term.append({**item, "records": records, "last": task["updated_at"][:10]})
        elif task["outputs"]:
            drafts.append(item)
        if task["status"] in ("waiting_user", "blocked"):
            held.append({**item, "status": task["status"]})
        asks += [{**item, "text": text} for text in board.asks(task)]
    todos = [{"id": todo["task"]["id"], "title": todo["task"]["title"], "text": todo["text"], "day": todo["day"].isoformat(),
              "clock": todo["clock"], "overdue": todo["bucket"] == "overdue"}
             for todo in board.todos(state["tasks"], now.date()) if todo["bucket"] != "later"]
    return {"kind": kind, "period": name, "first": first.isoformat(), "last": last.isoformat(),
            "generated_at": now.strftime("%Y-%m-%d %H:%M:%S+08:00"), "unfinished": now < end,
            "counts": {key: len(items) for key, items in groups.items()}, **groups, "estimated": estimated,
            **({"long_term": long_term} if kind == "weekly" else {}),
            "now": {"drafts": drafts, "asks": asks, "todos": todos, "held": held} if latest else None}


def _listed(words: dict, lines: list[str], limit: int) -> list[str]:
    shown = [f"- {line}" for line in lines[:limit]]
    return shown + ([f"- {words['more'].format(n=len(lines) - limit)}"] if len(lines) > limit else [])


def render(data: dict, language: str) -> str:
    words, weekly = (EN if language == "en" else ZH), data["kind"] == "weekly"
    say = lambda key, **values: words[key].format(**values)
    named = lambda item: say("in_project", title=item["title"], project=item["project_name"])
    out = [say(data["kind"], period=data["period"], first=data["first"], last=data["last"]), ""]

    def section(heading: str, lines: list[str], limit: int = DAILY_LIMIT) -> None:
        if lines:
            out.extend(["", f"## {words[heading]}", "", *_listed(words, lines, limit)])

    counts = data["counts"]
    span = say("span", first=data["first"], last=data["last"]) if weekly else data["first"]
    if data["unfinished"]:
        span += say("so_far", clock=data["generated_at"][:16])
    if any(counts.values()):
        changes = words["comma"].join(say(key, n=counts[key]) for key in ("completed", "created", "updated", "undelivered")
                                      if key != "undelivered" or counts[key])
        files = words["comma"].join(say(key, n=counts[key]) for key in ("draft", "final"))
        out.append(f"{span}{words['colon']}{changes}{words['semicolon']}{files}{words['stop']}")
    else:
        out.append(say("nothing", span=span))

    if weekly:
        long_ids = {item["id"] for item in data["long_term"]}
        done = {item["id"] for item in data["completed"] + data["undelivered"]}
        projects: dict[str, list[str]] = {}
        for key in ("completed", "created", "updated", "undelivered"):
            for item in data[key]:
                # One line per task: what it ended the week as. Long-term tasks have their own section.
                if (key == "created" and item["id"] in done) or (key == "updated" and item["id"] in long_ids):
                    continue
                projects.setdefault(item["project_name"], []).append(f"{words['h_' + key]}{words['colon']}{item['title']}")
        if projects:
            out.extend(["", f"## {words['h_projects']}"])
            for name, lines in projects.items():
                out.extend(["", f"### {name}", "", *_listed(words, lines, PROJECT_LIMIT)])
        section("h_long", [say("records", title=item["title"], n=item["records"]) if item["records"]
                           else say("silent", title=item["title"], day=item["last"]) for item in data["long_term"]], PROJECT_LIMIT)
    else:
        for key in ("completed", "created", "updated", "undelivered"):
            section("h_" + key, [named(item) for item in data[key]])
    present = data["now"]
    if present:
        section("h_asks", [say("in_project", title=item["text"], project=item["title"]) for item in present["asks"]], PROJECT_LIMIT)
        section("h_todos", [" ".join(filter(None, (item["day"], item["clock"], say("in_project", title=item["text"], project=item["title"]))))
                            + (words["comma"] + words["overdue"] if item["overdue"] else "") for item in present["todos"]], PROJECT_LIMIT)
        if weekly and present["drafts"]:
            section("h_drafts", [named(item) for item in present["drafts"]], PROJECT_LIMIT)
            out.extend(["", words["organize"]])
        section("h_held", [named(item) + words["colon"] + words[item["status"]] for item in present["held"]], PROJECT_LIMIT)
    if data["estimated"]:
        section("h_notes", [say("estimated", n=data["estimated"])])
    return "\n".join(out) + "\n"
