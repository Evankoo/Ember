"""设置: the page shell (head, actions, section links) and the Skills module (summary, shared
dependency groups, category rail, search and issue filter, rows). ember_ui/static/settings.js
filters the Skills list. Sections each edition owns (health, catalogs) are
passed in as markup. render(page) returns markup only. Keys (optional ones may be omitted):

  intro            optional sentence under the title
  actions_html     controls in the head
  nav              [{href, label, attrs: [(name, value)]}] section links
  health_html, modules_html   edition sections: the status bar under the navigation, then the Skills module and the edition's own catalogs

  skills           {snapshot, summary, dependencies: {note, groups: [{profile, title, guidance, detail,
                    count}]}, categories: [{key, label, count, note}], rows: [{name, display_name,
                    description, category, category_label, profile, state, state_label,
                    details: [(label, value)]}]}; the full inventory sits in a closed 查看全部
                    disclosure below the shared-dependency rows
"""
from __future__ import annotations

import html

from .task_detail import _attrs

ISSUE_STATES = ("needs-config", "unavailable", "unverified")


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def head(page: dict) -> str:
    links = "".join(f'<a href="{_esc(link["href"])}"{_attrs(link.get("attrs"))}>{html.escape(link["label"])}</a>' for link in page.get("nav", ()))
    intro = str(page.get("intro") or "").strip()
    intro_html = f"<p>{html.escape(intro)}</p>" if intro else ""
    return (
        f'<header class="settings-hub-head"><div><h1>设置</h1>{intro_html}</div><div class="settings-hub-actions">{page.get("actions_html", "")}</div></header>\n    '
        f'<nav class="settings-section-nav" aria-label="设置页内导航">{links}</nav>'
    )


def _row_facts(row: dict) -> str:
    status = f'<span class="skill-status {_esc(row["state"])}">{html.escape(row["state_label"])}</span>'
    if "where" not in row:  # an edition without client and usage facts keeps category and state
        return f'<span class="setting-category">{html.escape(row["category_label"])}</span>{status}'
    return (
        f'<span class="skill-fact skill-fact-state">{status}<small>{html.escape(row["reason"])}</small></span>'
        f'<span class="skill-fact skill-fact-where">{html.escape(row["where"])}<small>{html.escape(row["where_scope"])}</small></span>'
        f'<span class="skill-fact skill-fact-usage">{html.escape(row["usage"])}<small>{html.escape(row["last_used"])}</small></span>'
    )


def _row(row: dict) -> str:
    details = "".join(f'<span>{html.escape(label)} <code>{html.escape(value)}</code></span>' if label else f"<span>{html.escape(value)}</span>" for label, value in row.get("details", ()))
    search = " ".join((row["name"], row["display_name"], row["category_label"], row["description"])).lower()
    folded = ' data-skill-folded="1"' if row.get("folded") else ""
    marks = " ".join(key for key in ("idle", "pending") if row.get(key))
    folded += f' data-skill-marks="{_esc(marks)}"' if marks else ""
    return (
        f'<details class="compact-skill-row{" with-facts" if "where" in row else ""}"{folded} data-compact-skill data-skill-category="{_esc(row["category"])}" data-skill-profile="{_esc(row["profile"])}" data-skill-state="{_esc(row["state"])}" data-skill-search="{_esc(search)}">'
        f'<summary><span class="setting-identity"><strong>{html.escape(row["display_name"])}</strong><small>{html.escape(row["description"])}</small></span>{_row_facts(row)}'
        f'<span class="skill-detail-toggle"><span>详细信息</span><span>收起</span></span></summary>'
        f'<div class="compact-skill-detail">{details}</div></details>'
    )


def _category_button(category: dict) -> str:
    note = str(category.get("note") or "").strip()
    note_html = f"<small>{html.escape(note)}</small>" if note and "无异常" not in note and note != "已添加" else ""
    return (
        f'<button class="skill-category-button" type="button" data-skill-category-filter="{_esc(category["key"])}" aria-pressed="false">'
        f'<span>{html.escape(category["label"])}</span><b>{int(category["count"])}</b>{note_html}</button>'
    )


def skills(data: dict) -> str:
    rows = data.get("rows", [])
    href = str(data.get("inventory_href") or "")
    standalone = data.get("standalone")
    dependencies = data.get("dependencies") or {}
    groups = dependencies.get("groups", ())
    note = str(dependencies.get("note") or "").strip()
    dependency_html = (
        f'<div class="settings-dependency-summary"><div class="settings-dependency-heading"><strong>{len(groups)} 组共用依赖</strong>{f"<small>{html.escape(note)}</small>" if note else ""}</div>'
        + "".join(
            f'<article class="settings-dependency-row" data-capability-dependency="{_esc(group["profile"])}" data-capability-skill-count="{int(group["count"])}"><div><strong>{html.escape(group["title"])}<small>{int(group["count"])} 项</small></strong>'
            f'<small>{html.escape(group["detail"])}</small></div>'
            + (
                f'<a class="button" href="{_esc(href)}?skill_profile={_esc(group["profile"])}">查看这组 {int(group["count"])} 项</a></article>'
                if href else
                f'<button class="button" type="button" data-skill-profile-filter="{_esc(group["profile"])}" aria-pressed="false">查看这组 {int(group["count"])} 项</button></article>'
            )
            for group in groups
        ) + "</div>"
        if groups else ""
    )
    buttons = [f'<button class="skill-category-button active" type="button" data-skill-category-filter="all" aria-pressed="true"><span>全部 Skills</span><b>{len(rows)}</b></button>']
    buttons += [_category_button(category) for category in data.get("categories", ())]
    issues = sum(row["state"] in ISSUE_STATES for row in rows)
    snapshot = f' data-capability-snapshot="{_esc(data["snapshot"])}"' if data.get("snapshot") else ""
    fold = data.get("fold")
    fold_html = (
        f'<button class="skill-fold-row" id="compactSkillFold" type="button" data-skill-category-filter="{_esc(fold["category"])}" aria-pressed="false">'
        f'<strong>{html.escape(fold["label"])}</strong><span>{html.escape(fold["detail"])}</span></button>'
        if fold else ""
    )
    head_html = (
        '<div class="compact-skill-head" aria-hidden="true"><span>能力</span><span>能否使用</span><span>在哪能用</span><span>近 30 天任务</span><span></span></div>'
        if any("where" in row for row in rows) else ""
    )
    maintenance = "".join(
        f'<button class="skill-issue-filter" type="button" data-skill-maintenance="{_esc(item["key"])}" aria-pressed="false">{html.escape(item["label"])} {int(item["count"])}</button>'
        for item in data.get("maintenance", ())
    )
    browser_open, browser_close = (
        ('<div class="settings-skill-browser" id="compactSkillBrowser">', "</div>") if standalone else
        (f'<details class="settings-skill-browser" id="compactSkillBrowser"><summary>查看全部 {len(rows)} 项 Skills</summary>', "</details>")
    )
    workspace = (
        f'{browser_open}'

        f'<div class="settings-skill-workspace"><nav class="skill-category-rail" aria-label="Skill 分类">{"".join(buttons)}</nav><div class="skill-results"><div class="settings-skill-tools">'
        '<input id="compactSkillSearch" type="search" placeholder="搜索 Skill 名称或用途" aria-label="搜索 Skill 名称或用途">'
        f'<button class="skill-issue-filter" id="compactSkillIssueFilter" type="button" aria-pressed="false">只看待核对 {issues}</button>{maintenance}<span id="compactSkillCount">{len(rows)} 项</span></div>'
        f'<div class="compact-skill-list" id="compactSkillList">{head_html}{"".join(_row(row) for row in rows)}{fold_html}</div><div class="library-empty" id="compactSkillEmpty" hidden>没有匹配的 Skill。</div></div></div>{browser_close}'
    )
    if href:
        workspace = f'<a class="settings-skill-link" href="{_esc(href)}">查看全部 {len(rows)} 项 Skills</a>'
    if standalone:
        return (
            f'<section class="settings-hub paper-management-page skills-page" id="skills"{snapshot}>'
            f'<header class="settings-hub-head"><div><a class="skills-page-back" href="/settings">设置</a><h1>Skills</h1></div>'
            f'<div class="settings-hub-actions">{standalone["status_html"]}{standalone["actions_html"]}</div></header>'
            f'<div class="settings-skills-module"><div class="settings-skills-head"><div></div><div><strong>{len(rows)} 项已添加</strong><span>{html.escape(data.get("summary", ""))}</span></div></div>{dependency_html}{workspace}</div></section>'
        )
    return (
        f'<section class="settings-skills-module" id="skills"{snapshot}><div class="settings-skills-head"><div><h2>Skills</h2></div>'
        f'<div><strong>{len(rows)} 项已添加</strong><span>{html.escape(data.get("summary", ""))}</span></div></div>{dependency_html}'
        f'{workspace}</section>'
    )


def render(page: dict) -> str:
    return (
        f'<section class="settings-hub paper-management-page">\n    {head(page)}\n    {page.get("health_html", "")}\n    '
        f'{skills(page.get("skills") or {})}\n    {page.get("modules_html", "")}\n    </section>'
    )
