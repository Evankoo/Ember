"""首页 and project pages built on 项目 → 事项 → 任务卡: rows grouped under folding bars on the left,
a side panel on the right that shows background facts or, once a card is picked, that card.
ember_ui/static/board.js and board.css drive and style both. home(page) and project(page) take one
dictionary and return markup only. Shared shapes:

  card    {id, title, href, state: wait | doing | done, ask, result, project, matter, path, updated,
           long_term}; ask is the first step waiting on 伊万, result where the work stands
  todo    {text, label, overdue, project, href}
  copy    {action, fields: [(name, value)], label}: a button that asks the server for that action's
          prompt and copies it; nothing is opened

home(page)     {date, csrf, start_all, attention_html, command_html, waiting: [card], todos: [todo],
                later_todos: [todo], todo_until, start: copy shown while there is no work yet, matters: [matter], loose: [{title, href, cards}], recent: [card],
                stale: [card], updated_note, overview_html, cards: [card]}; matter = {id, name, when, href, project,
                waiting, active}
project(page)  {title, category, csrf, view, action_link: {label, href | attrs}, copy, groups: [{duty, matters}],
                other: matter, aim, about, duties: [name], entries: [{label, value, kind}],
                timeline: [(date, text)], health: {label, detail}, intro_html, files_html, cards: [card]};
                matter = {id, name, when, goal, closed, todos, open: [card], done: [card], copy, unfolded,
                older: {count, href} for finished cards left to the full list}
"""
from __future__ import annotations

import html
import json

from .task_detail import _attrs

_MARK = {
    "wait": '<circle cx="8.5" cy="8.5" r="6.5"/><path d="M8.5 5v4M8.5 11.7v.1"/>',
    "doing": '<circle cx="8.5" cy="8.5" r="6.5"/><path class="f" d="M8.5 5a3.5 3.5 0 0 1 0 7z"/>',
    "done": '<circle class="f" cx="8.5" cy="8.5" r="7"/><path d="m5.7 8.7 2 2 3.8-4.2"/>',
    "todo": '<rect x="2.5" y="3.5" width="12" height="11" rx="1.5"/><path d="M2.5 7h12M6 2v3M11 2v3"/>',
}
_MARK_LABEL = {"wait": "等你定", "doing": "进行中", "done": "已完成", "todo": "近期待办"}


def _esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _icon(kind: str) -> str:
    return f'<svg class="bd-icon {kind}" viewBox="0 0 17 17" role="img" aria-label="{_MARK_LABEL[kind]}">{_MARK[kind]}</svg>'


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def copy_button(copy: dict, css: str = "bd-copy") -> str:
    """A button that copies one action's prompt; the server builds it when pressed."""
    fields = _esc(json.dumps([["action_path", copy["action"]], *map(list, copy.get("fields", ()))], ensure_ascii=False))
    label = f' aria-label="复制提示词：{_esc(copy["label"])}"' if copy.get("label") else ""
    return f'<button class="{css}" type="button" data-board-copy="{fields}"{label}>复制提示词</button>'


def card_row(card: dict, *, show_project: bool = True) -> str:
    ask = f'<span class="bd-ask" title="{_esc(card["ask"])}">{_esc(card["ask"])}</span>' if card.get("ask") and card["state"] == "wait" else ""
    project = f'<span class="bd-project">{_esc(card.get("project"))}</span>' if show_project else ""
    return (f'<button class="bd-row bd-card{" done" if card["state"] == "done" else ""}" type="button" data-board-card="{_esc(card["id"])}" data-kind="{card["state"]}">'
            f'{_icon(card["state"])}<span class="bd-text">{_esc(card["title"])}</span>{ask}{project}<time>{_esc(card.get("updated"))}</time></button>')


def todo_row(todo: dict, *, show_project: bool = True) -> str:
    late = '<span class="bd-late">已过日期</span>' if todo.get("overdue") else ""
    name = _esc(todo.get("project"))
    project = "" if not show_project else (
        f'<a class="bd-project" href="{_esc(todo["href"])}">{name}</a>' if name and todo.get("href") else f'<span class="bd-project">{name}</span>')
    return (f'<div class="bd-row bd-todo" data-kind="todo" title="{_esc(todo["text"])}">{_icon("todo")}<span class="bd-text">{_esc(todo["text"])}</span>'
            f'{late}{project}<time>{_esc(todo["label"])}</time></div>')


def group(title: str, note: str, body: str, *, unfolded: bool = True, extra: str = "", tail: str = "", anchor: str = "") -> str:
    ident = f' id="{_esc(anchor)}"' if anchor else ""
    return (f'<details class="bd-group"{ident}{" open" if unfolded else ""}><summary><i class="bd-caret" aria-hidden="true"></i>'
            f'<b>{_esc(title)}</b>{extra}<span class="bd-note">{_esc(note)}</span>{tail}</summary>{body}</details>')


def _fold(title: str, note: str, body: str) -> str:
    return (f'<details class="bd-fold"><summary><i class="bd-caret" aria-hidden="true"></i><span>{_esc(title)}</span>'
            f'<em>{_esc(note)}</em></summary>{body}</details>')


def _tabs(tabs, active: str) -> str:
    buttons = "".join(
        f'<button type="button" role="tab" id="boardTab-{key}" aria-controls="boardView-{key}" aria-selected="{str(key == active).lower()}" data-board-tab="{key}"'
        f'{"" if key == active else " tabindex=-1"}>{label}</button>' for key, label in tabs)
    return f'<div class="bd-tabs" role="tablist">{buttons}</div>'


def _view(key: str, active: str, body: str, css: str = "") -> str:
    return (f'<div class="bd-view{css}" id="boardView-{key}" role="tabpanel" aria-labelledby="boardTab-{key}" data-board-view="{key}"'
            f'{"" if key == active else " hidden"}>{body}</div>')


def _panel(info: str) -> str:
    return (f'<aside class="bd-panel" id="boardPanel" aria-label="补充信息"><div data-board-info>{info}</div>'
            '<div class="bd-peek" data-board-peek hidden tabindex="-1"></div></aside>')


def _shell(kind: str, page: dict, head: str, views: str) -> str:
    cards = {card["id"]: card for card in page.get("cards", ())}
    return (f'<div class="bd" data-board="{kind}" data-csrf="{_esc(page.get("csrf"))}"><header class="bd-head">{head}</header>{views}'
            f'<script type="application/json" id="boardCards">{_json(cards)}</script></div>')


def _active_note(count: int) -> str:
    return f"{count} 张进行中" if count else "没有进行中的任务卡"


def _start(copy: dict) -> str:
    """A home page with nothing on it yet: two ways to give it something."""
    return ('<section class="bd-start"><h2>从这里开始</h2><p>把手头的事告诉 AI，它会先问清楚，再整理成项目和任务卡，你同意了才建。以后这里就会列出等你定的、近期要做的和在做的事。</p>'
            f'<div>{copy_button(copy, "button primary").replace("复制提示词</button>", "让 AI 看看我手头的事</button>")}'
            '<button class="button ghost" type="button" data-new-project>新建一个项目</button></div>'
            '<small>第一个按钮会复制一段提示词，粘贴到你想用的 AI 工具里就行。</small></section>')


def _side_cards(cards) -> str:
    return "".join(f'<button class="bd-side" type="button" data-board-card="{_esc(card["id"])}"><time>{_esc(card["updated"])}</time><span>{_esc(card["title"])}</span></button>'
                   for card in cards)


def _matter_link(matter: dict) -> str:
    waiting = f'<span class="bd-wait">等你定 {matter["waiting"]}</span>' if matter.get("waiting") else ""
    return (f'<a class="bd-row bd-matter-link" href="{_esc(matter["href"])}"><i class="bd-caret" aria-hidden="true"></i><b class="bd-text">{_esc(matter["name"])}</b>'
            f'<span class="bd-when">{_esc(matter.get("when"))}</span>{waiting}<span class="bd-project">{_esc(matter["project"])}</span>'
            f'<time>{_active_note(matter["active"]).replace("的任务卡", "")}</time></a>')


def home(page: dict) -> str:
    active = "all" if page.get("start_all") else "now"
    head = (f'<p class="bd-crumb">{_esc(page.get("date"))}</p><div class="bd-title"><h1>首页</h1>'
            '<div class="bd-search" id="boardSearch"><input id="boardSearchInput" type="search" autocomplete="off" placeholder="搜索事项、待办、任务卡、项目" '
            'aria-label="搜索事项、近期待办、全部任务卡和项目" aria-controls="boardSearchResults" aria-expanded="false">'
            '<div class="bd-results" id="boardSearchResults" hidden></div></div></div>'
            + _tabs((("now", "现在"), ("all", "全部任务卡")), active))
    waiting, todos, later, matters = page.get("waiting", []), page.get("todos", []), page.get("later_todos", []), page.get("matters", [])
    blocks = []
    if waiting:
        blocks.append(group("等你定", f"{len(waiting)} 件", "".join(map(card_row, waiting))))
    if todos or later:
        body = "".join(map(todo_row, todos)) or '<p class="bd-empty">这几天没有。</p>'
        if later:
            body += _fold("更晚的和没定日子的", f"{len(later)} 件", "".join(map(todo_row, later)))
        blocks.append(group("近期待办", page.get("todo_until", ""), body))
    if matters:
        blocks.append(group("在做的事项", f"{len(matters)} 个", "".join(map(_matter_link, matters))))
    loose = page.get("loose", [])
    if loose:
        body = "".join(_fold(item["title"], f'{len(item["cards"])} 张进行中', "".join(card_row(card, show_project=False) for card in item["cards"])) for item in loose)
        blocks.append(group(page.get("loose_title") or "没归到事项的任务卡", f'{sum(len(item["cards"]) for item in loose)} 张进行中', body, unfolded=not matters))
    if page.get("start"):
        blocks.insert(0, _start(page["start"]))
    elif not blocks:
        blocks.append('<p class="bd-empty">现在没有进行中的任务卡。</p>')
    info = "".join(f"<h2>{title}</h2>{_side_cards(cards)}" for title, cards in (("最近做完的", page.get("recent")), ("很久没动的", page.get("stale"))) if cards)
    info += (f'<h2>什么时候更新</h2><p class="bd-soft">{_esc(page.get("updated_note"))}</p>')
    now = f'<div class="bd-main">{page.get("attention_html", "")}{page.get("command_html", "")}{"".join(blocks)}</div>{_panel(info)}'
    return _shell("home", page, head, _view("now", active, now, " bd-split") + _view("all", active, page.get("overview_html", "")))


def _matter_group(matter: dict) -> str:
    waiting = sum(card["state"] == "wait" for card in matter["open"])
    extra = (f'<span class="bd-when">{_esc(matter["when"])}</span>' if matter.get("when") else "") + (
        f'<span class="bd-wait">等你定 {waiting}</span>' if waiting else "")
    note = f'办完于 {matter["closed"]}' if matter.get("closed") else _active_note(len(matter["open"]))
    body = f'<p class="bd-goal">做完是：{_esc(matter["goal"])}</p>' if matter.get("goal") else ""
    body += "".join(todo_row(todo, show_project=False) for todo in matter.get("todos", ()))
    body += "".join(card_row(card, show_project=False) for card in matter["open"])
    if matter.get("done"):
        rows = "".join(card_row(card, show_project=False) for card in matter["done"])
        older = matter.get("older")
        if older:
            rows += f'<p class="bd-empty">更早完成的 {older["count"]} 张在<a href="{_esc(older["href"])}">全部任务卡</a>里。</p>'
        body += _fold("已完成", f'{len(matter["done"]) + (older["count"] if older else 0)} 张', rows)
    return group(matter["name"], note, body or '<p class="bd-empty">还没有任务卡。</p>', unfolded=matter.get("unfolded", True),
                 extra=extra, tail=copy_button(matter["copy"]) if matter.get("copy") else "", anchor=f'matter-{matter["id"]}' if matter.get("id") else "")


def _entry(entry: dict) -> str:
    value = _esc(entry["value"])
    name = (f'<a href="{value}" target="_blank" rel="noopener noreferrer">{_esc(entry["label"])}</a>' if entry.get("kind") == "url"
            else f'<span title="{value}">{_esc(entry["label"])}</span>')
    return f'<div class="bd-entry">{name}<button type="button" data-project-entry-copy="{value}" aria-label="复制{_esc(entry["label"])}的路径或网址">复制</button></div>'


def timeline(items) -> str:
    return '<ul class="bd-timeline">' + "".join(f'<li><time>{_esc(day)}</time><span>{_esc(text)}</span></li>' for day, text in items) + "</ul>"


def intro(sections) -> str:
    """项目介绍: a table of contents beside sections of {id, title, html, folds: [{title, note, html}]}."""
    toc = "".join(f'<a href="#{_esc(item["id"])}">{_esc(item["title"])}</a>' for item in sections)
    body = "".join(
        f'<section id="{_esc(item["id"])}"><h2>{_esc(item["title"])}</h2><div class="article md">{item.get("html", "")}</div>'
        + "".join(f'<details class="bd-doc-fold"><summary><i class="bd-caret" aria-hidden="true"></i><b>{_esc(fold["title"])}</b><span>{_esc(fold.get("note"))}</span></summary>'
                  f'<div class="article md">{fold["html"]}</div></details>' for fold in item.get("folds", ()))
        + "</section>" for item in sections)
    return f'<div class="bd-doc"><nav class="bd-toc" aria-label="项目介绍目录">{toc}</nav><div>{body}</div></div>'


def _intro_tools(copy: dict, csrf: str) -> str:
    """项目介绍 is kept up to date by AI: copy the prompt, or read it and add a request first."""
    fields = "".join(f'<input type="hidden" name="{_esc(key)}" value="{_esc(value)}">' for key, value in (("csrf", csrf), *copy.get("fields", ())))
    return ('<div class="bd-doc-tools"><p><b>维护项目介绍</b>介绍由 AI 更新：它读这个项目的任务卡，把已经定下来的变化写进来。</p>'
            f'<form method="post" action="{_esc(copy["action"])}" data-execution-confirm data-execution-label="{_esc(copy["label"])}">{fields}'
            f'<button class="button ghost" type="submit" data-execution-confirm-trigger>先看一眼</button></form>{copy_button(copy, "button bd-head-copy")}</div>')


def project(page: dict) -> str:
    active = page.get("view") if page.get("view") in {"matters", "intro", "files"} else "matters"
    link = page.get("action_link")
    actions = ("" if not link else f'<a class="button ghost" href="{_esc(link["href"])}">{_esc(link["label"])}</a>' if link.get("href")
               else f'<button class="button ghost" type="button"{_attrs(link["attrs"])}>{_esc(link["label"])}</button>') + (
        copy_button(page["copy"], "button bd-head-copy") if page.get("copy") else "")
    tabs = [("matters", "事项"), ("intro", "项目介绍")] + ([("files", "文件")] if page.get("files_html") else [])
    head = (f'<p class="bd-crumb">{_esc(page.get("category"))}</p><div class="bd-title"><h1>{_esc(page["title"])}</h1><div class="bd-actions">{actions}</div></div>'
            + _tabs(tabs, active))
    groups = page.get("groups", [])
    blocks = "".join(
        (f'<h2 class="bd-duty">{_esc(item["duty"])}</h2>' if item.get("duty") else "") + "".join(map(_matter_group, item["matters"]))
        for item in groups)
    other = page.get("other")
    if other:
        blocks += ('<h2 class="bd-duty">没有归到事项</h2>' if groups else "") + _matter_group(other)
    if not blocks:
        blocks = '<p class="bd-empty">还没有任务卡。点右上角“复制提示词”，粘贴到你想用的 AI 工具里就能开始。</p>'
    waiting = sum(card["state"] == "wait" for card in page.get("cards", ()))
    tools = ('<div class="bd-tools" role="group" aria-label="筛选事项和任务卡"><button type="button" data-board-filter="all" aria-pressed="true">全部</button>'
             f'<button type="button" data-board-filter="wait" aria-pressed="false">等你定{f" {waiting}" if waiting else ""}</button>'
             '<button type="button" data-board-filter="todo" aria-pressed="false">近期待办</button>'
             '<input id="boardFilterInput" type="search" placeholder="搜索这个项目" aria-label="搜索这个项目的事项、待办和任务卡"></div>')
    about = page.get("about")
    info = '<h2>想做成什么</h2>' + (f'<p>{_esc(page["aim"])}</p>' if page.get("aim") else '<p class="bd-missing">还没写，等你说一两句。</p>')
    if page.get("health"):
        info += f'<h2>系统状态</h2><p>{_esc(page["health"]["label"])}<br><span class="bd-soft">{_esc(page["health"]["detail"])}</span></p>'
    info += '<h2>这是什么</h2>' + (f'<p class="bd-clamp">{_esc(about)}</p>' if about else '<p class="bd-soft">项目介绍还没写或暂时读不到。</p>')
    info += '<button class="bd-more" type="button" data-board-go="intro">看完整介绍</button>'
    if page.get("duties"):
        info += f'<h2>属于哪块责任</h2><p>{_esc("、".join(page["duties"]))}</p>'
    if page.get("entries"):
        info += f'<h2>常用入口</h2>{"".join(map(_entry, page["entries"]))}'
    if page.get("timeline"):
        info += f'<h2>最近动态</h2>{timeline(page["timeline"])}'
    views = (_view("matters", active, f'<div class="bd-main">{tools}{blocks}<p class="bd-empty" id="boardNoMatch" hidden>没有找到。</p></div>{_panel(info)}', " bd-split")
             + _view("intro", active, (_intro_tools(page["intro_copy"], page.get("csrf", "")) if page.get("intro_copy") else "") + page.get("intro_html", "")))
    if page.get("files_html"):
        switch = ('<div class="bd-tools" role="group" aria-label="文件来源"><button type="button" data-board-files="delivery" aria-pressed="true">交付文件'
                  f' {int(page.get("delivery_count", 0))}</button><button type="button" data-board-files="input" aria-pressed="false">输入资料 {int(page.get("input_count", 0))}</button></div>')
        views += _view("files", active, switch + page["files_html"])
    return _shell("project", page, head, views)


def search_results(groups) -> str:
    """The home search panel: [{title, total, more_href, items: [{href, title, note, meta, state}]}]."""
    out = []
    for item in groups:
        rows = "".join(
            f'<a class="bd-result" href="{_esc(row["href"])}">{_icon(row["state"]) if row.get("state") else ""}<span><b>{_esc(row["title"])}</b>'
            + (f'<small>{_esc(row["note"])}</small>' if row.get("note") else "") + f'</span><em>{_esc(row.get("meta"))}</em></a>'
            for row in item["items"])
        more = (f'<a class="bd-result-more" href="{_esc(item["more_href"])}">看全部 {item["total"]} 张</a>'
                if item.get("more_href") and item["total"] > len(item["items"]) else "")
        out.append(f'<section><h2>{_esc(item["title"])} <span>{item["total"]}</span></h2>{rows}{more}</section>')
    return "".join(out) or '<p class="bd-empty">没有找到。文件和输入资料在“资料”页搜。</p>'
