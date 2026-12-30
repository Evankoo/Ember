"""Page data for the shared interface templates (ember_ui, copied verbatim from the full workbench).

Each function reads this local workspace's snapshot and returns the dictionary a template takes;
the template, not this module, decides the markup. Controls that act on the workspace are plain
buttons handled by app.js; task mutations follow the daily Skill workflow.
"""
from __future__ import annotations

import html
import re
from urllib.parse import quote

from .ember_ui.markdown import markdown_to_html
from .ember_ui.marks import execution_confirm_button
from . import i18n
from .i18n import t
from . import language as lang
from datetime import date, datetime, timedelta

from .store import STALE_ACTIVE_DAYS, is_stale

from . import board
from .ember_ui.pages import board as board_template, home, library as library_template, project as project_template, projects as projects_template, review as review_template, settings as settings_template, shell as shell_template, task_detail

STATUS_NAMES = {"active": "进行中", "waiting_user": "待确认", "blocked": "受阻", "completed": "已完成"}
# A project's current focus older than this many days is marked as possibly out of date.
FOCUS_STALE_DAYS = 30
EXECUTOR_NAMES = {"codex": "Codex", "opencode": "OpenCode", "claude-code": "Claude Code", "workbuddy": "WorkBuddy",
                  "qianwen-office": "千问办公", "doubao-work": "豆包工作", "external": "外部", "manual": "人工"}
# Entries the program writes itself; consecutive ones of the same kind fold into one row.
MACHINE_LOG_KINDS = ("添加输入快照", "添加草稿交付", "登记输入引用")
BODY_SECTIONS = (("任务目标", "goal"), ("任务描述", "description"), ("当前结果", "current"), ("下一步", "next"))
WORK_NAMES = {"text": "文字", "image": "图片", "video": "视频", "audio": "音频", "data": "数据", "mixed": "混合", "system": "系统"}
KIND_NAMES = {"input": "输入资料", "draft": "待你确认的成果", "formal": "已确认的成果", "inbox": "收件箱"}
# 任务检视 is the open-source page for organizing tasks; there is no archive center here.
HOME_INTENTS = [{"pattern": "整理|任务主线|合并|拆分", "label": "看起来像任务整理", "href": "#review", "target": "任务整理"}]


def size_label(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{n / 1024:.1f} KB" if n >= 1024 else f"{n or 0} B"


def task_href(task_id: str) -> str:
    return f"#task/{quote(task_id, safe='')}"


def _button(label: str, *attrs: tuple[str, str], disabled: bool = False) -> dict:
    return {"label": label, "attrs": list(attrs), "disabled": disabled}


def _log_entries(task: dict) -> list[tuple[str, str]]:
    entries = []
    for log in task.get("logs") or []:
        date, text = str(log.get("date") or ""), str(log.get("text") or "")
        entries.append((date.replace("T", " ")[:16], text) if date else task_detail.split_log_text(text))
    return entries


def _body_markdown(task: dict) -> str:
    return "\n\n".join(f"## {t(title)}\n\n{task[key]}" for title, key in BODY_SECTIONS if str(task.get(key) or "").strip())


def _project_name(projects: dict, project_id: str) -> str:
    project = projects.get(project_id)
    return project["name"] if project else t("独立任务")


def task_page(snapshot: dict, task_id: str) -> dict | None:
    """The task detail page data, or None when the task is not in this workspace."""
    tasks = {item["id"]: item for item in snapshot["tasks"]}
    task = tasks.get(task_id)
    if task is None:
        return None
    files = {item["id"]: item for item in snapshot["files"]}
    projects = {item["id"]: item for item in snapshot["projects"]}
    outputs = [files[value] for value in task.get("outputs") or [] if value in files]
    inputs = [files[value] for value in task.get("inputs") or [] if value in files]
    delivery = outputs[0]["kind"] if outputs else ("draft" if task.get("artifact_mode") == "delivery" else "")
    related_tasks = [tasks[value] for value in task.get("related") or [] if value in tasks] if task.get("kind") == "task_line" else []
    project = projects.get(task["project"])
    parent = next((item for item in snapshot["tasks"] if item.get("kind") == "task_line" and task_id in (item.get("related") or [])), None)
    body = _body_markdown(task)
    ident = task["id"]
    task_folder = {**_button(t("打开交付文件夹"), ("data-action", "reveal-folder"), ("data-id", ident), ("data-folder", "delivery"), disabled=not outputs),
                   "disabled_reason": t("尚无交付文件夹")}
    has_input_snapshot = any(item["taskId"] == ident and item["kind"] == "input" for item in inputs)
    input_folder = _button(t("打开输入目录"), ("data-action", "reveal-folder"), ("data-id", ident), ("data-folder", "input"), disabled=not has_input_snapshot)
    open_task = task["status"] != "completed"
    has_materials = bool(delivery or inputs or related_tasks)
    logs = _log_entries(task)
    return {
        "task_id": ident, "title": task["title"], "status": task["status"],
        "status_label": t(STATUS_NAMES.get(task["status"], task["status"])),
        "project_title": project["name"] if project else t("独立任务"),
        "project_href": f"#project/{quote(task['project'], safe='')}" if project else "#review",
        "updated_label": str(task.get("updated_at") or task.get("date") or "")[:16],
        "parent": {"title": parent["title"], "href": task_href(parent["id"])} if parent else None,
        "body_html": markdown_to_html(body),
        "technical": [f"Skill {'、'.join(task.get('skills_used') or []) or t('未记录')}",
                      t("AI 工具 {name}", name=t(EXECUTOR_NAMES.get(task.get('executor') or '', task.get('executor') or t('未记录'))))],
        "log": {"entries": logs, "machine_prefixes": tuple(t(kind) for kind in MACHINE_LOG_KINDS)} if logs else None,
        "related": [{"task_id": item["id"], "title": item["title"], "href": task_href(item["id"]), "status": item["status"],
                     "status_label": t(STATUS_NAMES.get(item["status"], item["status"]))} for item in related_tasks] if task.get("kind") == "task_line" else None,
        "continue": {"confirm_label": t("核对提示词并继续任务") if open_task else t("基于已完成任务新建"), "form": {
            "hidden": [("task_id", ident)],
            "attrs": [("data-task-continue-form", None), ("data-execution-confirm", None),
                      ("data-execution-label", t("继续当前任务") if open_task else t("基于已完成任务新建"))]}},
        "folder_control": task_folder if outputs else None,
        "long_term": bool(task.get("long_term")),
        "materials": {
            "delivery": delivery,
            "input_count": len(inputs),
            "folder_controls": [input_folder, *([task_folder] if outputs else [])],
            # Input rows carry the file ID, which the page's preview adapter resolves.
            "inputs": [{"name": item["name"], "preview": item["id"],
                        "meta": f"{t('快照') if item['taskId'] == ident and item['kind'] == 'input' else t('引用')} · {size_label(item['bytes'])}"
                                + (f" · {item['purpose']}" if item.get("purpose") else ""),
                        "control": _button("Finder", ("data-action", "reveal"), ("data-id", item["id"]), ("data-mode", "reveal"))}
                       for item in inputs],
        } if has_materials else None,
    }


def render_task(snapshot: dict, task_id: str) -> str | None:
    page = task_page(snapshot, task_id)
    return None if page is None else task_detail.render(page)


def _progress(task: dict) -> str:
    """The opening sentence of the task's current result, or its description before there is one."""
    current = " ".join(str(task.get("current") or "").split()).replace("`", "").replace("**", "")
    sentence = re.match(r".+?(?:[。！？]|$)", current)
    return sentence.group(0) if sentence else task.get("description") or task.get("goal") or ""


def home_page_data(snapshot: dict) -> dict:
    """The home page: request input, task metadata for search rows, and the task browser."""
    projects = {item["id"]: item for item in snapshot["projects"]}
    # Latest update first; long-term tasks are not pinned, the 长期任务 filter finds them.
    tasks = sorted(snapshot["tasks"], key=lambda item: str(item.get("updated_at") or item.get("date") or ""), reverse=True)
    rows, project_options = [], {}
    for task in tasks:
        project_label = _project_name(projects, task["project"])
        project_options.setdefault(task["project"], project_label)
        status, work_type = task["status"], task.get("work_type") or ""
        rows.append({
            "task_id": task["id"], "title": task["title"], "href": task_href(task["id"]), "long_term": bool(task.get("long_term")),
            "description": _progress(task), "project_slug": task["project"], "project_label": project_label,
            "status": status, "status_label": t("未交付关闭") if task.get("closed_undelivered") else t(STATUS_NAMES.get(status, status)),
            "work_type": work_type, "type_label": t(WORK_NAMES.get(work_type, work_type)),
            "updated": str(task.get("updated_at") or task.get("date") or "")[:16], "stale": is_stale(task),
            "search": " ".join(str(value or "") for value in (task["title"], task.get("description"), task.get("goal"), task.get("current"), project_label,
                                                             task["project"], task["id"], work_type, status)).lower(),
        })
    return {
        "form": {"hidden": []},
        "task_meta": {row["task_id"]: {"title": row["title"], "project": row["project_label"], "status": row["status"],
                                       "status_label": row["status_label"], "updated": row["updated"] or t("未记录")} for row in rows},
        "intents": [{**intent, "pattern": t(intent["pattern"]), "label": t(intent["label"]), "target": t(intent["target"])} for intent in HOME_INTENTS],
        "task_href_base": "#task/", "review_href": "#review",
        "overview": {
            "rows": rows,
            "projects": sorted(((slug, label) for slug, label in project_options.items() if slug), key=lambda item: item[1]),
            "types": [(key, t(label)) for key, label in WORK_NAMES.items() if any(task.get("work_type") == key for task in tasks)],
            "stale_days": STALE_ACTIVE_DAYS,
        },
    }


# ---------- 首页与项目页：项目 → 事项 → 任务卡 ----------
OPEN_STATUSES = ("active", "waiting_user", "blocked")
RECENT_DONE, SEARCH_LIMIT = 6, 8
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _today() -> date:
    return date.today()


def _long_day(day: date) -> str:
    return f"{_MONTHS[day.month - 1]} {day.day}" if i18n.language() == "en" else f"{day.month} 月 {day.day} 日"


def _short_day(value: object) -> str:
    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not match:
        return ""
    label = f"{int(match[2])}/{int(match[3])}"
    try:
        near = abs((date(int(match[1]), int(match[2]), int(match[3])) - _today()).days) < 180
    except ValueError:
        near = False
    return label if near else f"{match[1]}/{label}"


def project_href(project_id: str, matter: str = "") -> str:
    return f"#project/{quote(project_id, safe='')}" + (f"/{matter}" if matter else "")


def _newest(items) -> list[dict]:
    return sorted(items, key=lambda item: str(item.get("updated_at") or item.get("date") or ""), reverse=True)


def _board_context(snapshot: dict) -> tuple[dict, dict]:
    """Projects by ID and the 事项 each project card lists."""
    projects = {item["id"]: item for item in snapshot["projects"]}
    return projects, {key: board.matters(item.get("overview") or "") for key, item in projects.items()}


def _board_card(task: dict, projects: dict, known: dict, documents: str = "") -> dict:
    waiting = board.asks(task) if task["status"] in OPEN_STATUSES else []
    if task["status"] == "waiting_user" and not waiting:
        waiting = [step["text"] for step in board.steps(task)][:1]
    result = board.plain(task.get("current") or task.get("description") or task.get("goal") or "")
    return {
        "id": task["id"], "title": task["title"], "href": task_href(task["id"]),
        "state": "done" if task["status"] == "completed" else "wait" if waiting or task["status"] == "waiting_user" else "doing",
        "ask": waiting[0] if waiting else "", "asks": waiting, "result": result[:400] + ("…" if len(result) > 400 else ""),
        "project": _project_name(projects, task["project"]), "long_term": bool(task.get("long_term")),
        "matter": next((item["name"] for item in known.get(task["project"], ()) if item["id"] == task.get("matter")), ""),
        "path": f"{documents}/{task['path']}" if documents and task.get("path") else task.get("path", ""), "updated": _short_day(task.get("updated_at")),
    }


def _board_todos(tasks: list[dict], projects: dict) -> list[dict]:
    today = _today()
    rows = []
    for item in board.todos(tasks, today):
        task, label = item["task"], _short_day(item["day"])
        rows.append({"text": item["text"], "label": " ".join(filter(None, (t("今天") if item["bucket"] == "today" else label, item["clock"]))),
                     "overdue": item["bucket"] == "overdue", "bucket": item["bucket"], "slug": task["project"], "matter_id": task.get("matter") or "",
                     "project": _project_name(projects, task["project"]) if task["project"] != "independent" else task["title"],
                     "href": task_href(task["id"])})
    return rows


def _new_task_copy(project_id: str, label: str, matter: str = "") -> dict:
    return {"action": "/actions/new-task", "fields": [("project", project_id)] + ([("matter", matter)] if matter else []), "label": label}


def home_board_data(snapshot: dict) -> dict:
    """What 首页 shows, all of it from this workspace's task cards and project cards."""
    projects, known = _board_context(snapshot)
    documents, today = snapshot.get("documents_path", ""), _today()
    tasks = _newest(snapshot["tasks"])
    active = [(task, _board_card(task, projects, known, documents)) for task in tasks if task["status"] in OPEN_STATUSES]
    names = {(key, item["id"]) for key, items in known.items() for item in items}
    place = lambda task: (task["project"], task.get("matter") or "")  # noqa: E731
    matters = []
    for key, items in known.items():
        for item in items:
            if item["closed"]:
                continue
            mine = [card for task, card in active if place(task) == (key, item["id"])]
            matters.append({**item, "href": project_href(key, item["id"]), "project": projects[key]["name"], "active": len(mine),
                            "waiting": sum(card["state"] == "wait" for card in mine)})
    loose: dict[str, list[dict]] = {}
    for task, card in active:
        if place(task) not in names:
            loose.setdefault(card["project"], []).append(card)
    todos = _board_todos([task for task, _ in active], projects)
    recent = [_board_card(task, projects, known, documents) for task in tasks if task["status"] == "completed"][:RECENT_DONE]
    # The installation's own card is not yet work of the user's: until there is some, offer two ways to begin.
    started = bool(matters) or any(projects.get(task["project"], {}).get("kind") != "system" for task, _ in active)
    weekday = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[today.weekday()] if i18n.language() == "en" else "周" + "一二三四五六日"[today.weekday()]
    overview = home_page_data(snapshot)
    return {
        "date": f"{weekday}, {_long_day(today)}" if i18n.language() == "en" else f"{_long_day(today)}，{weekday}",
        "waiting": [card for _, card in active if card["state"] == "wait"],
        "todos": [item for item in todos if item["bucket"] != "later"], "later_todos": [item for item in todos if item["bucket"] == "later"],
        "todo_until": t("到 {day}", day=_long_day(today + timedelta(days=board.NEAR_DAYS))), "matters": matters,
        "loose": [{"title": title, "cards": cards} for title, cards in sorted(loose.items(), key=lambda pair: -len(pair[1]))],
        "loose_title": "" if matters else t("进行中的任务卡"), "recent": recent,
        "stale": [card for task, card in active if is_stale(task)], "cards": [card for _, card in active] + recent,
        "updated_note": t("任务卡一改，刷新页面就是新的。任务卡“下一步”里以“我：”开头的事列在“等你定”，开头写了日期的列在“近期待办”。"),
        "start": None if started else {"action": "/actions/start", "fields": [], "label": t("让 AI 看看我手头的事")},
        "command_html": home.command_shell(overview), "overview_html": home.task_overview(overview["overview"]),
    }


def render_home(snapshot: dict) -> str:
    return board_template.home(home_board_data(snapshot))


def board_search(snapshot: dict, query: str) -> str:
    """One search over 事项, 近期待办, every task card and 项目."""
    query = " ".join(str(query or "").split())[:160]
    words = query.casefold().split()
    if not words:
        return ""
    match = lambda *fields: all(word in " ".join(str(field or "") for field in fields).casefold() for word in words)  # noqa: E731
    projects, known = _board_context(snapshot)
    tasks = sorted(_newest(snapshot["tasks"]), key=lambda task: task["status"] == "completed")
    cards = {task["id"]: _board_card(task, projects, known) for task in tasks}
    full = lambda task: (task["title"], task["id"], task["goal"], task["description"], task["current"], task["next"], cards[task["id"]]["project"], cards[task["id"]]["matter"])  # noqa: E731
    found = [task for task in tasks if match(*full(task))]
    groups = [
        (t("事项"), [{"title": item["name"], "note": item["goal"], "href": project_href(key, item["id"]),
                    "meta": " · ".join(filter(None, (projects[key]["name"], t("已办完") if item["closed"] else item["when"])))}
                   for key, items in known.items() for item in items if match(item["name"], item["goal"], item["id"], item["duty"])], ""),
        (t("近期待办"), [{"title": item["text"], "href": item["href"], "state": "todo", "meta": " · ".join(filter(None, (item["project"], item["label"])))}
                     for item in _board_todos([task for task in tasks if task["status"] in OPEN_STATUSES], projects) if match(item["text"], item["project"])], ""),
        (t("任务卡"), [{"title": cards[task["id"]]["title"], "note": cards[task["id"]]["ask"] or cards[task["id"]]["result"], "href": cards[task["id"]]["href"],
                    "state": cards[task["id"]]["state"], "meta": f'{cards[task["id"]]["project"]} · {cards[task["id"]]["updated"]}'} for task in found],
         f"#home/all/{quote(query, safe='')}"),
        (t("项目"), [{"title": item["name"], "href": project_href(key)} for key, item in projects.items() if match(item["name"], key, item.get("description"))], ""),
    ]
    return board_template.search_results([{"title": title, "total": len(items), "items": items[:SEARCH_LIMIT], "more_href": more}
                                          for title, items, more in groups if items])


def home_search(snapshot: dict, query: str) -> dict:
    """Tasks and registered materials matching the query, in the full workbench's result shape."""
    query = " ".join(str(query or "").split())[:160]
    needle = query.casefold()
    if not needle:
        return {"query": "", "items": []}
    projects = {item["id"]: item for item in snapshot["projects"]}
    tasks = {item["id"]: item for item in snapshot["tasks"]}
    results = []
    for task in snapshot["tasks"]:
        fields = [task["title"], task.get("goal"), task.get("description"), task.get("current"), task.get("next"), task["id"]]
        matched = next((str(value) for value in fields if value and needle in str(value).casefold()), None)
        if matched is None:
            continue
        results.append((0 if matched == task["title"] else 1, str(task.get("updated_at") or ""), {
            "kind": "task", "kind_label": t("任务"), "title": task["title"], "task_id": task["id"],
            "project": _project_name(projects, task["project"]), "status": t(STATUS_NAMES.get(task["status"], task["status"])),
            "updated": str(task.get("updated_at") or "")[:16] or t("未记录"), "evidence": "" if matched == task["title"] else matched[:120]}))
    for item in snapshot["files"]:
        if item["kind"] == "inbox" or not item.get("taskId"):
            continue
        fields = [item["name"], item["relative_path"], item.get("purpose")]
        if not any(value and needle in str(value).casefold() for value in fields):
            continue
        owner = tasks.get(item["taskId"], {})
        kind = "input" if item["kind"] == "input" else "delivery"
        results.append((0 if needle in item["name"].casefold() else 1, str(item.get("updated_at") or ""), {
            "kind": kind, "kind_label": t("输入") if kind == "input" else t("交付"), "title": item["name"], "task_id": item["taskId"],
            "related_task": owner.get("title", ""), "project": _project_name(projects, item.get("project") or owner.get("project", "")),
            "subtype": t(KIND_NAMES.get(item["kind"], item["kind"])), "updated": item.get("updated_at") or t("未记录"),
            "evidence": f"{t(KIND_NAMES.get(item['kind'], item['kind']))} · {item['relative_path']}", "purpose": item.get("purpose") or "",
            "source_locator": item["relative_path"], "preview_url": f"api/home/file-preview?id={quote(item['id'], safe='')}",
            "previewable": True, "selection": {"file_id": item["id"]}}))
    # Title matches first, tasks before materials, then the most recently updated.
    results.sort(key=lambda entry: (entry[0], entry[2]["kind"] != "task", "".join(chr(0x10FFFF - ord(char)) for char in entry[1])))
    return {"query": query, "items": [entry[2] for entry in results[:80]]}


def task_preview(snapshot: dict, task_id: str) -> dict | None:
    task = next((item for item in snapshot["tasks"] if item["id"] == task_id), None)
    if task is None:
        return None
    projects = {item["id"]: item for item in snapshot["projects"]}
    return {"task_id": task["id"], "title": task["title"], "project": _project_name(projects, task["project"]),
            "status_label": t(STATUS_NAMES.get(task["status"], task["status"])), "updated_at": str(task.get("updated_at") or "")[:16] or t("未记录"),
            "body_html": markdown_to_html(_body_markdown(task)), "detail_url": task_href(task["id"]),
            "status": task["status"], "has_delivery": bool(task.get("outputs"))}


def file_preview(meta: dict) -> dict:
    """A material in the shape the shared preview renderers take; `meta` is Workspace.read_file()."""
    kind = meta.get("preview") or "file"
    data = {"name": meta["name"], "mime": meta.get("media_type", ""), "size": meta.get("bytes", 0), "relative_path": meta["relative_path"],
            "raw_url": f"api/preview?id={quote(meta['id'], safe='')}", "kind": kind}
    if isinstance(meta.get("text"), str):
        markdown_file = meta["name"].lower().endswith((".md", ".markdown"))
        data["kind"] = "markdown" if markdown_file else "text"
        data["body_html"] = markdown_to_html(meta["text"]) if markdown_file else f'<pre class="library-text-preview">{html.escape(meta["text"])}</pre>'
    return data


FOUR_COLUMNS = "| 类型 | 环境 | 路径或网址 | 用途与访问说明 |\n| --- | --- | --- | --- |"


def card_sections(markdown: str) -> dict[str, str]:
    """The project card's level-two sections; "" holds the text before the first one."""
    body = re.sub(r"^#\s+.*\n?", "", str(markdown or ""), count=1)
    parts = re.split(r"(?m)^##\s+(.+?)\s*$", body)
    sections = {"": parts[0].strip()}
    for index in range(1, len(parts), 2):
        # English cards use the English headings; both map to the same internal names.
        sections[lang.EN.internal(parts[index])] = (parts[index + 1] if index + 1 < len(parts) else "").strip()
    return sections


def project_focus(project: dict) -> dict:
    """The project's current focus: the opening sentence of its card's 当前阶段, dated by the card's last change.

    A card without 当前阶段 falls back to its older 当前重点, then to the focus that registries kept before 0.24.0.
    """
    sections = card_sections(project.get("overview") or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", sections.get("当前阶段") or sections.get("当前重点") or "")
    text = re.sub(r"(?m)^\s*(?:[-*+]|\d+\.)\s+", "", text).replace("`", "").replace("**", "")
    full = " ".join(text.split())
    if full in ("", "待确认。", t("待确认。")):
        full = " ".join(str(project.get("focus") or "").split())
    first = re.match(r".+?(?:[。！？]|[.!?](?=\s|$))", full)
    result = {"focus": first.group(0) if first else full, "focus_full": full}
    updated = str(project.get("overview_updated") or "")
    try:
        stamp = datetime.fromisoformat(updated.replace(" ", "T"))
    except ValueError:
        return {**result, "updated": ""}
    age = (datetime.now(stamp.tzinfo) - stamp).days
    return {**result, "updated": updated[:16], "focus_updated": updated[:10], "focus_stale": age > FOCUS_STALE_DAYS}


def _entry_markdown(markdown: str) -> str:
    """Older cards used a three-column table without the environment; read it as this machine."""
    lines, out, index = markdown.splitlines(), [], 0
    while index < len(lines):
        if re.fullmatch(r"\|\s*类型\s*\|\s*路径或网址\s*\|\s*用途\s*\|\s*", lines[index]) and index + 1 < len(lines):
            out.append(FOUR_COLUMNS)
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", lines[index].strip()[1:-1])]
                out.append(f"| {cells[0]} | {t('本机')} | {cells[1] if len(cells) > 1 else ''} | {cells[2] if len(cells) > 2 else ''} |")
                index += 1
            continue
        out.append(lines[index])
        index += 1
    return "\n".join(out)


def _entry_parts(markdown: str, project: dict) -> list[dict]:
    parts = []
    for part in project_template.entry_parts(_entry_markdown(markdown)):
        if isinstance(part, str):
            parts.append({"html": markdown_to_html(part)})
            continue
        rows = []
        for label, environment, value, note in part:
            kind = project_template.locator_kind(value)
            actions = ""
            if kind == "path" and value in (project.get("locations") or []):
                actions = (f'<button type="button" class="button ghost" data-action="reveal-location" data-id="{html.escape(project["id"], quote=True)}" '
                           f'data-location="{html.escape(value, quote=True)}">{t("打开目录")}</button>')
            rows.append({"label": label, "environment": environment, "value": value, "kind": kind, "note": note, "actions_html": actions})
        parts.append({"rows": rows})
    return parts


def _timeline(markdown: str) -> list[tuple[str, str]]:
    return sorted(((day, board.plain(text)) for day, text in re.findall(r"^[-*]\s+(\d{4}-\d{2}-\d{2})\s*[：:]\s*(.+)$", str(markdown or ""), re.M)), reverse=True)


def _project_timeline(project: dict, sections: dict) -> str:
    # Older registries kept the timeline in the project registry instead of the card.
    return sections.get("时间线") or "\n".join(f"- {item.get('date', '')}：{item.get('title', '')}" + (f"。{item['text']}" if item.get("text") else "")
                                             for item in project.get("timeline") or [])


def _project_about(project: dict, sections: dict) -> str:
    name = next((name for name in ("项目总览", "当前概况", "系统总览") if sections.get(name)), "")
    return sections.get(name) or sections.get("") or project.get("description") or ""


def project_intro_sections(project: dict, card_path: str) -> list[dict]:
    """The project card as reading sections; long rules and older records fold, nothing is left out."""
    sections = card_sections(project.get("overview") or "")
    out = [{"id": "intro-about", "title": t("这是什么"), "html": markdown_to_html(_project_about(project, sections))}]
    entries = sections.get("工作位置与入口") or sections.get("系统入口") or ""
    parts = _entry_parts(entries, project) if entries else []
    unlisted = [path for path in project.get("locations") or [] if path not in entries]
    if unlisted:
        parts.append({"rows": [row for path in unlisted for part in _entry_parts(f"{FOUR_COLUMNS}\n| {t('本机工作目录')} | {t('本机')} | {path} | |", project) for row in part.get("rows", ())]})
    if parts:
        out.append({"id": "intro-entries", "title": t("入口"), "html": project_template.entries(parts)})
    if sections.get("范围与要求"):
        head, *chunks = re.split(r"(?m)^### ", sections["范围与要求"])
        out.append({"id": "intro-rules", "title": t("规则"), "html": markdown_to_html(head),
                    "folds": [{"title": board.plain(name), "html": markdown_to_html(text)} for name, _, text in (chunk.partition("\n") for chunk in chunks)]})
    if sections.get("当前阶段"):
        out.append({"id": "intro-stage", "title": t("现在到哪了"), "html": markdown_to_html(sections["当前阶段"])})
    shown = {"", "项目总览", "当前概况", "系统总览", "工作位置与入口", "系统入口", "范围与要求", "当前阶段", "时间线", "事项", "想做成什么"}
    out += [{"id": f"intro-more-{index}", "title": name, "html": markdown_to_html(text)}
            for index, (name, text) in enumerate(sections.items()) if name not in shown and text]
    timeline = _project_timeline(project, sections)
    items = _timeline(timeline)
    if items and len(items) == len(re.findall(r"(?m)^[-*]\s", timeline)):
        older = [{"title": t("更早的记录"), "note": t("{count} 条", count=len(items) - 5), "html": board_template.timeline(items[5:])}] if len(items) > 5 else []
        out.append({"id": "intro-timeline", "title": t("时间线"), "html": board_template.timeline(items[:5]), "folds": older})
    elif timeline:
        out.append({"id": "intro-timeline", "title": t("时间线"), "html": markdown_to_html(timeline)})
    path = html.escape(card_path, quote=True)
    out.append({"id": "intro-card", "title": t("说明正本"), "html": f'<p><code>{path}</code> <button class="bd-copy" type="button" data-project-entry-copy="{path}">{t("复制路径")}</button></p>'})
    return [item for item in out if item["html"] or item.get("folds")]


def project_board_data(snapshot: dict, project_id: str) -> dict | None:
    """A project or system page: its 事项 with their dated steps and cards, and what its project card says."""
    projects, known = _board_context(snapshot)
    project = projects.get(project_id)
    if project is None:
        return None
    system, documents = project.get("kind") == "system", snapshot.get("documents_path", "")
    tasks = _newest(task for task in snapshot["tasks"] if task["project"] == project_id)
    matters, names = known[project_id], {item["id"] for item in known[project_id]}
    cards = {task["id"]: _board_card(task, projects, known, documents) for task in tasks}
    held = lambda matter, done: [cards[task["id"]] for task in tasks if (task.get("matter") or "") == matter and (task["status"] == "completed") == done]  # noqa: E731
    todos = _board_todos([task for task in tasks if task["status"] in OPEN_STATUSES], projects)
    groups: list[dict] = []
    for matter in sorted(matters, key=lambda item: bool(item["closed"])):
        mine, opened = [item for item in todos if item["matter_id"] == matter["id"]], held(matter["id"], False)
        duty = t("已经办完") if matter["closed"] else matter["duty"]
        block = next((item for item in groups if item["duty"] == duty), None)
        if block is None:
            groups.append(block := {"duty": duty, "matters": []})
        block["matters"].append({**matter, "todos": mine, "open": opened, "done": held(matter["id"], True),
                                 "copy": None if matter["closed"] else _new_task_copy(project_id, matter["name"], matter["id"]),
                                 "unfolded": bool(mine or opened) and not matter["closed"]})
    loose = [task for task in tasks if (task.get("matter") or "") not in names]
    loose_open = [cards[task["id"]] for task in loose if task["status"] != "completed"]
    loose_done = [cards[task["id"]] for task in loose if task["status"] == "completed"]
    if len(groups) == 1 and not loose_open:
        groups[0]["duty"] = ""
    other = None
    if loose:
        other = {"name": t("其他任务卡") if matters else t("任务卡"), "todos": [item for item in todos if item["matter_id"] not in names], "open": loose_open,
                 "done": loose_done[:8], "older": {"count": len(loose_done) - 8, "href": f"#home/all//{quote(project_id, safe='')}"} if len(loose_done) > 8 else None}
    sections = card_sections(project.get("overview") or "")
    entries = [row for part in _entry_parts(sections.get("工作位置与入口") or sections.get("系统入口") or "", project) for row in part.get("rows", ()) if row.get("kind")]
    files = [item for item in snapshot["files"] if item.get("project") == project_id]
    card_path = f"{documents}/{project['card_path']}" if project.get("card_path") else ""
    return {
        "title": project["name"], "category": project.get("category") or (t("系统") if system else ""), "view": "",
        "action_link": {"label": t("新建任务"), "attrs": [("data-action", "new-task"), ("data-project", project_id)]},
        "copy": _new_task_copy(project_id, project["name"]),
        "intro_copy": {"action": "/actions/maintain-project-intro", "fields": [("project", project_id)], "label": t("维护项目介绍")},
        "groups": groups, "other": other, "cards": list(cards.values()), "aim": board.aim(project.get("overview") or ""),
        "about": board.plain(_project_about(project, sections)), "entries": entries[:4],
        "timeline": _timeline(_project_timeline(project, sections))[:3],
        "health": {"label": t("正常"), "detail": t("本机工作区可读取")} if system else None,
        "intro_html": board_template.intro(project_intro_sections(project, card_path)),
        "delivery_count": sum(item["kind"] in ("draft", "formal") for item in files), "input_count": sum(item["kind"] == "input" for item in files),
        "files_html": library_template.pane({"materials": library_materials(snapshot, project_id), "project": (project_id, project["name"]),
                                             "forms": _library_forms(), "browser": {"sync_url": False, "controller": "EmberProjectMaterialSwitch"}}) if files or not system else "",
    }


def render_project(snapshot: dict, project_id: str) -> dict | None:
    page = project_board_data(snapshot, project_id)
    return None if page is None else {"html": board_template.project(page)}


def _days_ago(task: dict, now: float) -> float:
    stamp = _epoch(task.get("updated_at") or task.get("date") or "")
    return (now - stamp) / 86400 if stamp else float("inf")


def _project_health(tasks: list[dict], now: float) -> tuple[str, str, str]:
    active = [task for task in tasks if task["status"] == "active"]
    if any(task["status"] == "blocked" for task in tasks):
        return "attention", t("需要关注"), t("有受阻任务")
    if any(task["status"] == "waiting_user" for task in tasks):
        return "waiting", t("等待确认"), t("有任务等待确认")
    if active and sum(_days_ago(task, now) > STALE_ACTIVE_DAYS for task in active) * 2 > len(active):
        return "stalled", t("推进放缓"), t("过半进行中任务超过 21 天未更新")
    return ("normal", t("正常推进"), t("有近期更新")) if active else ("normal", t("暂无进行中"), t("当前没有进行中的任务"))


def projects_page_data(snapshot: dict) -> dict:
    """项目视图: one card per project plus independent tasks, each with a three-column board."""
    now = datetime.now().timestamp()
    projects, tasks = snapshot["projects"], snapshot["tasks"]
    newest = lambda task: str(task.get("updated_at") or task.get("date") or "")  # noqa: E731
    recent = lambda items, days: [task for task in items if task["status"] == "completed" and _days_ago(task, now) <= days]  # noqa: E731
    row = lambda task: {"task_id": task["id"], "title": task["title"], "href": task_href(task["id"]), "long_term": bool(task.get("long_term")),  # noqa: E731
                        "return_column": task["status"] if task["status"] in ("active", "completed") else ""}

    def board(items):
        important = [task for task in items if task.get("important")]
        rest = [task for task in sorted(items, key=newest, reverse=True) if not task.get("important")]
        return [{"key": "important", "label": t("当前重要事项"), "empty": t("拖动任务到这里"), "rows": [row(task) for task in important]},
                {"key": "active", "label": t("进行中"), "empty": t("无进行中任务"), "rows": [row(task) for task in rest if task["status"] == "active"]},
                {"key": "completed", "label": t("近 30 天完成"), "empty": t("近 30 天无完成"), "rows": [row(task) for task in recent(rest, 30)]}]

    def review(project_id):
        return {"label": t("任务整理"), "href": "#review", "attrs": [("data-action", "review-project"), ("data-id", project_id)]}

    cards, attention = [], 0
    for project in projects:
        items = [task for task in tasks if task["project"] == project["id"]]
        key, label, reason = _project_health(items, now)
        attention += key != "normal"
        href = f"#project/{quote(project['id'], safe='')}"
        focus = project_focus(project)
        cards.append({"slug": project["id"], "title": project["name"], "href": href,
                      "category": f"c:{project['category']}" if project.get("category") else "other",
                      "status_key": key, "status_label": label, "focus": focus["focus"] or t("暂无明确推进主线"), "focus_title": focus["focus_full"],
                      "stats": [(sum(task["status"] == "active" for task in items), t("进行中")), (len(recent(items, 7)), t("近 7 天完成"))],
                      "lines": [t("主线更新于 {date}", date=focus["updated"] or t("未记录"))], "note": t("状态说明：{reason}", reason=reason),
                      "actions": [{"label": t("进入项目"), "href": href, "primary": True}, review(project["id"])], "columns": board(items)})
    independent = [task for task in tasks if (task["project"] or "independent") == "independent"]
    mainline = max((task for task in independent if task["status"] == "active" and task.get("kind") == "task_line"), key=newest, default=None)
    cards.append({"slug": "independent", "title": t("独立任务"), "href": "#review", "title_attrs": [("data-action", "review-project"), ("data-id", "independent")],
                  "category": "independent", "independent": True,
                  "focus": mainline["title"] if mainline else t("尚未形成任务主线"), "focus_href": task_href(mainline["id"]) if mainline else "",
                  "stats": [(sum(task["status"] == "active" for task in independent), t("进行中")), (len(recent(independent, 30)), t("近 30 天完成"))],
                  "note": t("独立任务可整理，并逐步形成项目。"), "board_label": t("独立任务看板"),
                  "actions": [{"label": t("查看独立任务"), "href": "#review", "primary": True, "attrs": [("data-action", "review-project"), ("data-id", "independent")]}, review("independent")],
                  "columns": board(independent)})
    order = {slug: index for index, slug in enumerate(snapshot.get("project_order") or [])}
    cards.sort(key=lambda card: order.get(card["slug"], len(order)))  # Saved card order; new projects go last.
    names = list(dict.fromkeys(project["category"] for project in projects if project.get("category")))
    uncategorized = sum(not project.get("category") for project in projects)
    filters = [("all", t("全部"), len(projects) + 1)] + [(f"c:{name}", name, sum(project.get("category") == name for project in projects)) for name in names]
    if names and uncategorized:
        filters.append(("other", t("未分类"), uncategorized))
    filters.append(("independent", t("独立任务"), 1))
    return {"counts": {"projects": len(projects), "active": sum(task["status"] == "active" for task in tasks), "attention": attention},
            "head_actions_html": f'<button class="button" type="button" data-new-project>{t("新建项目")}</button>',
            "filters": filters, "empty_html": t("这个分类下还没有项目。"), "cards": cards}


def render_projects(snapshot: dict) -> str:
    return projects_template.render(projects_page_data(snapshot))


def _task_text(task: dict) -> str:
    logs = " ".join(str(log.get("text") or "") for log in task.get("logs") or [])
    return " ".join(str(task.get(key) or "") for key in ("title", "goal", "description", "current", "next", "id")) + " " + logs


def _epoch(value: str) -> int:
    try:
        return int(datetime.fromisoformat(str(value).replace(" ", "T")).timestamp())
    except ValueError:
        return 0


def _weekly_summary(snapshot: dict, has_tasks: bool) -> str:
    """The full workbench's weekly summary; here the user's AI writes the report and saves it to the workspace."""
    latest = next((report for report in snapshot.get("reports") or [] if report.get("mode") == "weekly"), None)
    state = f'{latest["title"]} · {str(latest.get("date") or "")[:10] or t("未记录日期")}' if latest else t("还没有保存过每周整理")
    since = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    label = t("再次整理") if latest and str(latest.get("date") or "")[:10] >= since else t("开始整理")
    form = (f'<form class="action-form" id="weekly-prompt-form" data-execution-confirm data-execution-label="{label}">'
            f'<input type="hidden" name="weekly" value="1">{execution_confirm_button(t("复制提示词：{label}", label=label), disabled=not has_tasks)}</form>')
    return (f'<div class="review-weekly-summary"><span class="review-weekly-label">{t("上周整理")}</span><div class="weekly-state">{html.escape(state)}</div>'
            f'<div class="weekly-actions inline"><span class="weekly-action-label">{label}</span>{form}</div></div>')


def review_page_data(snapshot: dict) -> dict:
    """任务检视: every task, filter choices and the saved organization reports."""
    projects = {item["id"]: item for item in snapshot["projects"]}
    tasks = sorted(snapshot["tasks"], key=lambda item: str(item.get("updated_at") or item.get("date") or ""), reverse=True)
    used_projects = []
    for task in tasks:
        if task["project"] not in used_projects:
            used_projects.append(task["project"])
    return {
        "stats": {"tasks": len(tasks), "active": sum(task["status"] == "active" for task in tasks), "focus": sum(bool(task.get("important")) for task in tasks)},
        "head_html": _weekly_summary(snapshot, bool(tasks)),
        "form": {"hidden": []},
        "long_term_action": {"hidden": []},
        "projects": [(slug, _project_name(projects, slug)) for slug in used_projects],
        "types": [(key, t(label)) for key, label in WORK_NAMES.items() if any(task.get("work_type") == key for task in tasks)],
        "statuses": [(key, t(label)) for key, label in STATUS_NAMES.items()],
        "tasks": [{"task_id": task["id"], "title": task["title"], "long_term": bool(task.get("long_term")), "project": task["project"],
                   "project_label": _project_name(projects, task["project"]), "work_type": task.get("work_type") or "",
                   "type_label": t(WORK_NAMES.get(task.get("work_type") or "", task.get("work_type") or "")),
                   "status": task["status"], "status_label": t(STATUS_NAMES.get(task["status"], task["status"])),
                   "updated": str(task.get("updated_at") or task.get("date") or "")[:16] or t("未记录"),
                   "updated_sort": _epoch(task.get("updated_at") or task.get("date") or ""), "search": _task_text(task)} for task in tasks],
        "finder": {"hidden": [("task_id", "")], "attrs": [("data-task-folder-reveal", None)]},
        "reports": [{"task_id": report["id"], "title": report["title"], "mode": "weekly" if report.get("mode") == "weekly" else "selected",
                     "mode_label": t("按周整理") if report.get("mode") == "weekly" else t("按任务整理"), "status": "completed", "status_label": t("已保存"),
                     "updated": str(report.get("date") or "")[:16] or t("未记录"), "missing_report": False} for report in snapshot.get("reports") or []],
    }


def render_review(snapshot: dict) -> str:
    return review_template.render(review_page_data(snapshot))


def review_search(snapshot: dict, query: str, project: str = "", work_type: str = "", status: str = "") -> dict:
    """Tasks matching every word of the query, with the first matching passage as evidence."""
    words = [word.casefold() for word in str(query or "").split()][:12]
    items = []
    for task in snapshot["tasks"]:
        if (project and task["project"] != project) or (work_type and task.get("work_type") != work_type) or (status and task["status"] != status):
            continue
        text = _task_text(task)
        if not words or not all(word in text.casefold() for word in words):
            continue
        in_title = all(word in task["title"].casefold() for word in words)
        evidence = "" if in_title else next((value for value in [task.get("goal"), task.get("description"), task.get("current"), task.get("next")]
                                             + [log.get("text") for log in task.get("logs") or []] if value and words[0] in str(value).casefold()), "")
        items.append({"task_id": task["id"], "score": 2 if in_title else 1, "evidence": str(evidence)[:80]})
    return {"query": query, "items": items}


def report_preview(snapshot: dict, report_id: str) -> dict | None:
    report = next((item for item in snapshot.get("reports") or [] if item["id"] == report_id), None)
    if report is None:
        return None
    return {"report_available": True, "task_id": report["id"], "title": report["title"],
            "mode_label": t("按周整理") if report.get("mode") == "weekly" else t("按任务整理"), "updated_at": str(report.get("date") or "")[:16] or t("未记录"),
            "status": "completed", "status_label": t("已保存"), "body_html": markdown_to_html(report.get("content") or ""),
            "detail_url": "#review", "has_delivery": False}


SUBTYPES = {"draft": ("draft", "待你确认的成果"), "formal": ("final", "已确认的成果"), "input": ("snapshot", "快照")}
LIBRARY_FORMS = [
    {"kind": "delivery", "hidden": [], "label": "用所选交付文件开始处理", "confirm_label": "核对所选交付文件并开始处理"},
    {"kind": "input", "hidden": [], "label": "用所选输入资料开始处理", "confirm_label": "核对所选输入资料并开始处理"},
]


def _library_forms() -> list[dict]:
    return [{**form, "label": t(form["label"]), "confirm_label": t(form["confirm_label"])} for form in LIBRARY_FORMS]


def library_materials(snapshot: dict, project_id: str = "") -> list[dict]:
    """Registered materials in the full workbench's material record shape, newest first."""
    projects = {item["id"]: item for item in snapshot["projects"]}
    tasks = {item["id"]: item for item in snapshot["tasks"]}
    records = []
    for item in snapshot["files"]:
        if item["kind"] not in SUBTYPES or not item.get("taskId") or (project_id and item.get("project") != project_id):
            continue
        task = tasks.get(item["taskId"], {})
        subtype, subtype_label = SUBTYPES[item["kind"]]
        subtype_label = t(subtype_label)
        inside = item["id"].split(f"/{item['taskId']}/", 1)[-1]
        records.append({
            "kind": "input" if item["kind"] == "input" else "delivery", "name": item["name"], "relative_path": inside,
            "task_id": item["taskId"], "task_title": task.get("title", item["taskId"]), "project": item.get("project") or "independent",
            "project_title": _project_name(projects, item.get("project") or ""), "subtype": subtype, "subtype_label": subtype_label,
            "location": item.get("purpose") or (t("输入资料") if item["kind"] == "input" else t("交付目录")), "purpose": item.get("purpose") or "",
            "source_locator": item["relative_path"], "size": item.get("bytes", 0), "suffix": ("." + item["name"].rsplit(".", 1)[-1].lower()) if "." in item["name"] else "",
            "updated_at": item.get("updated_at") or "", "sort_time": item.get("updated_at") or "", "previewable": True, "selection": {"file_id": item["id"]},
        })
    records.sort(key=lambda record: record["sort_time"], reverse=True)
    return records


def render_library(snapshot: dict) -> str:
    materials = library_materials(snapshot)
    projects = {item["id"]: item for item in snapshot["projects"]}
    used = sorted({record["project"] for record in materials})
    return library_template.render({
        "materials": materials,
        "counts": {"delivery": sum(record["kind"] == "delivery" for record in materials), "input": sum(record["kind"] == "input" for record in materials)},
        "projects": [(slug, _project_name(projects, slug)) for slug in used], "forms": _library_forms(), "browser": {"sync_url": True},
    })


# The status bar under the navigation; app.js fills it only after 检查服务状态 (no login or model check).
SETTINGS_HEALTH_CHECK = '<button id="health-check-button" class="button" type="button" data-action="health-check">检查服务状态</button>'
SETTINGS_HEALTH = (
    '<section id="health-result" class="settings-health-summary" aria-live="polite"><div class="settings-health-main"><span class="settings-health-state">服务状态未检查</span></div>'
    f'<div class="settings-health-metrics">{SETTINGS_HEALTH_CHECK}</div></section>'
)


def render_settings(skills: list[dict]) -> str:
    """设置: the shared shell, status bar and Skills module. 检查更新 is the version line in the sidebar."""
    scroll = lambda target: [("data-action", "scroll-to"), ("data-id", target)]
    return settings_template.render({
        "nav": [{"href": "#settings", "label": "Skills", "attrs": scroll("skills")}],
        "health_html": t(SETTINGS_HEALTH),
        "skills": {
            # Registration is not proof that a model is signed in or can run; professional Skills are the user's own.
            "summary": t("基础 Skill · 登记不代表模型已登录或能够执行"),
            "categories": [{"key": "basic", "label": t("基础"), "count": len(skills), "note": t("已添加")}] if skills else [],
            "rows": [{"name": item["name"], "display_name": item["name"], "description": item.get("purpose") or t("已登记基础 Skill"),
                      "category": "basic", "category_label": t("基础"), "profile": "always", "state": "available", "state_label": item.get("version") or t("未登记版本"),
                      "details": [(t("登记文件"), f".agents/skills/{item['name']}/SKILL.md")]} for item in skills],
        },
    })


# ---------- 页面外壳 ----------
# The document and sidebar come from the full workbench's shell template. The workspace list is filled
# by app.js from render_sidebar(), which takes the favorites the browser keeps for this workspace.
SHARED_SCRIPTS = ("ember-ui", "sidebar", "execution-confirm", "new-project", "board", "task-detail", "home", "task-overview", "projects", "project",
                  "system", "review", "library", "settings")
PAGE_STYLES = ("board:board", "task-detail:task", "projects:projects", "project:project", "system:system", "settings:settings")
# (route, sidebar label, catalog key): the short Chinese labels match the full workbench; English keeps
# the page names (Projects, Review, Library), since 项目 and 资料 alone translate differently elsewhere.
PRIMARY_PAGES = (("home", "首页", "首页"), ("projects", "项目", "项目视图"), ("review", "整理", "任务检视"),
                 ("library", "资料", "资料浏览"), ("settings", "设置", "设置"))
CATEGORY_CLASSES = ("account_operations", "course_teaching", "novel_writing", "system_building")
WORKBENCH_DIALOG = ('<dialog id="workbench-dialog" class="paper-dialog workbench-dialog" aria-labelledby="dialog-title">'
                    '<header class="paper-dialog-head"><div><h2 id="dialog-title"></h2></div><button id="dialog-close" class="home-dialog-close" type="button" aria-label="{close}">×</button></header>'
                    '<div id="dialog-body" class="dialog-body"></div></dialog>')


def render_index() -> str:
    sidebar = shell_template.sidebar({
        "brand": {"href": "#home", "label": t("余烬首页"), "name": t("余烬"), "subtitle": t("AI 任务系统")},
        "aside_attrs": [("id", "sidebar"), ("aria-label", t("工作台导航"))],
        "nav_id": "sidebar-nav", "nav_attrs": [("aria-label", t("页面与工作区"))],
        "primary": [{"label": label if i18n.language() == i18n.DEFAULT else t(source), "href": f"#{key}",
                     "attrs": [("data-nav", key)]} for key, label, source in PRIMARY_PAGES],
        "workspace_id": "workspace-nav", "workspace_action": {"label": t("新建项目"), "attrs": [("data-new-project", None)]},
        "runtime_label": t("工作区状态"),
        "runtime_html": t('<span id="workspace-state" class="machine">正在读取工作区…</span><button id="update-button" class="sync-state version-update" type="button" data-action="check-update"></button>'),
    })
    styles = [("ember_ui/workbench.css", ())]
    styles += [(f"ember_ui/{name}.css", [("data-page-style", key), ("disabled", None)]) for name, key in (item.split(":") for item in PAGE_STYLES)]
    styles += [("assets/workbench-pages.css", ()), ("app.css", ())]
    english = i18n.language() == "en"
    page = shell_template.document({
        "title": t("余烬"), "meta": [("color-scheme", "light")], "icon": {"href": "assets/brand.svg", "type": "image/svg+xml"},
        "stylesheets": styles, "sidebar_html": sidebar,
        "sidebar_after_html": '<script src="ember_ui/sidebar-state.js"></script>',
        "main": {"class": "shell app-main", "attrs": [("tabindex", "-1")]},
        "content_html": t('<div class="loading-state" role="status">正在读取工作区…</div>'),
        "after_main_html": WORKBENCH_DIALOG.replace("{close}", t("关闭弹窗")) + shell_template.execution_dialog() + shell_template.new_project_dialog(""),
        "scripts": ([{"src": "i18n-catalog.js"}, {"src": "i18n.js"}] if english else [])
                   + [{"src": f"ember_ui/{name}.js"} for name in SHARED_SCRIPTS] + [{"src": "app.js"}],
    })
    # The shared shell is written for Chinese; an English workspace only changes its language tag.
    return page.replace('<html lang="zh-CN">', '<html lang="en">', 1) if english else page


def render_sidebar(snapshot: dict, favorites: list[str]) -> str:
    """The sidebar's workspace list: favorites first, then projects by category (or projects and systems)."""
    projects = snapshot["projects"]
    names = list(dict.fromkeys(project["category"] for project in projects if project.get("category")))
    saved = set(favorites)

    def row(project):
        category = CATEGORY_CLASSES[max(0, names.index(project["category"]) if project.get("category") in names else 0) % len(CATEGORY_CLASSES)]
        kind = t("系统") if project.get("kind") == "system" else t("项目")
        return {"slug": project["id"], "title": project["name"], "href": f"#project/{quote(project['id'], safe='')}", "category": category,
                "saved": project["id"] in saved, "link_attrs": [("data-project-nav", project["id"]), ("aria-label", t("{kind}：{name}", kind=kind, name=project["name"]))],
                "button_attrs": [("data-action", "favorite"), ("data-id", project["id"])]}

    if names:
        groups = [(name, [p for p in projects if p.get("category") == name]) for name in names] + [(t("未分类"), [p for p in projects if not p.get("category")])]
    else:
        groups = [(t("项目"), [p for p in projects if p.get("kind") != "system"]), (t("系统"), [p for p in projects if p.get("kind") == "system"])]
    return shell_template.workspace_nav({
        "favorites": [row(project) for project in projects if project["id"] in saved], "favorites_empty": t("点击项目旁的星标收藏"),
        "sections": [{"key": name, "label": name, "rows": [row(project) for project in members]} for name, members in groups],
    })

