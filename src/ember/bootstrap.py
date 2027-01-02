"""Install the portable system contract; never use private runtime configuration."""
from __future__ import annotations

from pathlib import Path

from . import __version__
from . import language as lang

PACKAGE = Path(__file__).resolve().parent
CONTRACT_FILES = ("AGENTS.md", "SOUL.md", "MEMORY.md", "RESOLVER.md", "WORKBENCH_DESIGN.md", "templates/task-card.md")
INIT_ROUTE = "- 首次安装或建立新工作区：读取 [ember-init](../.agents/skills/ember-init/SKILL.md)。"
INIT_ROOT_ROUTE = "| 首次安装 Skill | 系统目录 .agents/skills/ember-init/SKILL.md |"
# Translations of a template or Skill file live beside it under locale/<language>/ and replace it there.
LOCALE = "locale"
BUNDLED_SKILLS = (("ember-init", "首次安装、新手实操与确认完成后的引导清理"), ("ember", "按系统规则处理日常任务、资料与交付"),
                  ("ember-project", "确认建项方案，登记业务项目或系统工作区"), ("ember-review", "每周整理与所选任务整理，确认后晋级或收口"),
                  ("ember-report", "按任务卡生成日报和周报，只读"),
                  ("ember-skill-authoring", "按统一结构新建或修改用户自己的 Skill 并登记"),
                  ("poster-from-references", "去设计网站找参考，做新风格的海报，并按版权规则处理参考图和字体"))
# Added in 0.22.0, 0.29.0 and 0.31.0: workspaces created earlier may lack them, so they are checked only once registered.
OPTIONAL_SKILLS = ("ember-review", "ember-report", "ember-skill-authoring", "poster-from-references")
REQUIRED_SKILLS = ("ember", "ember-project")
# manifest.json lists here the optional Skills this workspace has already been given (since 0.29.1). One that is
# listed but gone was deleted by the user, so an upgrade does not install it again; `ember add-skills` does.
OFFERED = "offered_skills"


def init_routes(language: str = lang.DEFAULT) -> tuple[str, str]:
    return lang.text(language, INIT_ROUTE), lang.text(language, INIT_ROOT_ROUTE)


def localized_tree(root: Path, language: str = lang.DEFAULT) -> dict[str, bytes]:
    """Files of a template or Skill folder as installed in a workspace of `language`."""
    files = {}
    for source in sorted(root.rglob("*")):
        relative = source.relative_to(root)
        if (source.is_file() and "__pycache__" not in relative.parts and source.suffix != ".pyc"
                and source.name != ".DS_Store" and relative.parts[0] != LOCALE):
            files[relative.as_posix()] = source.read_bytes()
    translated = root / LOCALE / language
    if language != lang.DEFAULT and translated.is_dir():
        for source in sorted(translated.rglob("*")):
            if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
                files[source.relative_to(translated).as_posix()] = source.read_bytes()
    return files


def skill_tree(name: str, language: str = lang.DEFAULT) -> dict[str, bytes]:
    return localized_tree(PACKAGE / "skills" / name, language)


def install_workspace_contract(workspace):
    from .store import _parse_markdown

    language = workspace.language
    templates = localized_tree(PACKAGE / "templates", language)
    for name in CONTRACT_FILES:
        workspace._atomic_text(name, templates[name].decode("utf-8"), new=True)
    skills = []
    for name, purpose in BUNDLED_SKILLS:
        files = skill_tree(name, language)
        for relative, data in files.items():
            workspace._atomic_text(f".agents/skills/{name}/" + relative, data.decode("utf-8"), new=True)
        header, _ = _parse_markdown(files["SKILL.md"].decode("utf-8"), name)
        skills.append({"name": name, "version": header["version"], "path": f".agents/skills/{name}/SKILL.md", "purpose": workspace._w(purpose)})
    workspace._write_json("skills/manifest.json", {"version": 1, "skills": skills, OFFERED: list(OPTIONAL_SKILLS)}, new=True)
    workspace._atomic_text("skills/RESOLVER.md", workspace._w(RESOLVER), new=True)
    # A user's chosen name is local data, not an installation default in source code.
    if not workspace._safe("config/workspace.json").exists():
        workspace._write_json("config/workspace.json", {"name": workspace._w("余烬")}, new=True)


RESOLVER = ("# Skills Resolver\n\n- 首次安装或建立新工作区：读取 [ember-init](../.agents/skills/ember-init/SKILL.md)。\n- 日常任务入口与只读检索：读取 [ember](../.agents/skills/ember/SKILL.md)，先判断是否需要任务卡；跟随系统级 [AGENTS.md](../AGENTS.md)、项目说明与原任务。\n- 新建业务项目或系统工作区：读取 [ember-project](../.agents/skills/ember-project/SKILL.md)，先查重、展示方案并取得确认；不迁移资料或重分配任务。\n- 每周整理或整理所选任务：读取 [ember-review](../.agents/skills/ember-review/SKILL.md)，只保存建议报告，逐项确认后晋级或收口。\n- 生成日报或周报：读取 [ember-report](../.agents/skills/ember-report/SKILL.md)，按任务卡统计，只读，不改任务。\n- 新建或修改自己的 Skill：读取 [ember-skill-authoring](../.agents/skills/ember-skill-authoring/SKILL.md)，不改自带 Skill。\n- 找模板做海报或换个风格做海报：读取 [poster-from-references](../.agents/skills/poster-from-references/SKILL.md)，先找参考、避开重复，再按版权规则做图。\n- 其他业务 Skill 只在实际需要且可用时调用，不随余烬安装。\n- 初始化 Skill 不重置、迁移或升级现有工作区。\n")


def skill_route(name: str, language: str = lang.DEFAULT) -> str:
    """The workspace Resolver line for a bundled Skill, as `RESOLVER` writes it."""
    prefix = "- "
    for line in lang.text(language, RESOLVER).splitlines():
        if f"/{name}/SKILL.md" in line and line.startswith(prefix):
            return line
    raise KeyError(name)


def _registered(manifest) -> set:
    return {item.get("name") for item in manifest.get("skills", []) if isinstance(item, dict)}


def _entry(workspace, name: str) -> dict:
    from .store import _parse_markdown
    header, _ = _parse_markdown(skill_tree(name, workspace.language)["SKILL.md"].decode("utf-8"), name)
    return {"name": name, "version": header["version"], "path": f".agents/skills/{name}/SKILL.md",
            "purpose": workspace._w(dict(BUNDLED_SKILLS)[name])}


def _add_routes(workspace, routes: list[str], names) -> list[str]:
    missing = [line for line in (skill_route(name, workspace.language) for name in names) if line not in routes]
    anchor = next((index for index, line in enumerate(routes) if "/ember-project/SKILL.md" in line), len(routes) - 1)
    return routes[:anchor + 1] + missing + routes[anchor + 1:]


def settle_deleted_skills(workspace) -> list[str]:
    """Finish what deleting a bundled Skill's folder began, and return the names.

    An optional Skill without its folder loses its entry and route.
    A required Skill keeps or regains them, so the upgrade puts its files back.
    """
    with workspace._lock:
        manifest = workspace._json("skills/manifest.json")
        before = _registered(manifest)
        gone = [name for name in OPTIONAL_SKILLS
                if name in before and not workspace._safe(f".agents/skills/{name}").exists()]
        lost = [name for name in REQUIRED_SKILLS if name not in before]
        if not gone and not lost:
            return []
        skills = [item for item in manifest.get("skills", []) if not (isinstance(item, dict) and item.get("name") in gone)]
        manifest["skills"] = skills + [_entry(workspace, name) for name in lost]
        offered = manifest.get(OFFERED, [])
        manifest[OFFERED] = [name for name in OPTIONAL_SKILLS if name in offered or name in gone]
        routes = [line for line in workspace._text("skills/RESOLVER.md").rstrip("\n").splitlines()
                  if not any(f"/{name}/SKILL.md" in line for name in gone)]
        workspace._atomic_text("skills/RESOLVER.md", "\n".join(_add_routes(workspace, routes, lost)) + "\n")
        workspace._write_json("skills/manifest.json", manifest)
        return gone


def add_bundled_skills(workspace, *, restore: bool = True) -> dict:
    """Add bundled Skills the workspace lacks; only adds, never overwrites a folder or entry.

    With restore=False (an upgrade) the ones the user deleted stay deleted.
    """
    from .store import WorkspaceError
    with workspace._lock:
        verify_workspace_contract(workspace, repairable=True)
        settle_deleted_skills(workspace)
        manifest = workspace._json("skills/manifest.json")
        registered, offered = _registered(manifest), manifest.get(OFFERED, [])
        added, present, deleted = [], [], []
        for name in OPTIONAL_SKILLS:
            if name in registered:
                present.append(name)
                continue
            if name in offered and not restore:
                deleted.append(name)
                continue
            if workspace._safe(f".agents/skills/{name}").exists():
                raise WorkspaceError(f"系统目录已有未登记的 .agents/skills/{name}，未覆盖；请先比较后自行登记或改名。", 409)
            for relative, data in skill_tree(name, workspace.language).items():
                workspace._atomic_text(f".agents/skills/{name}/" + relative, data.decode("utf-8"), new=True)
            manifest.setdefault("skills", []).append(_entry(workspace, name))
            added.append(name)
        if added:
            routes = workspace._text("skills/RESOLVER.md").rstrip("\n").splitlines()
            workspace._atomic_text("skills/RESOLVER.md", "\n".join(_add_routes(workspace, routes, added)) + "\n")
        if added or offered != list(OPTIONAL_SKILLS):
            manifest[OFFERED] = list(OPTIONAL_SKILLS)
            workspace._write_json("skills/manifest.json", manifest)
        verify_workspace_contract(workspace, repairable=True)
        return {"added": added, "already_present": present, "deleted": deleted}


def verify_workspace_contract(workspace, *, repairable: bool = False):
    """Raise unless the rules and bundled Skills are in place; a deleted optional Skill is fine.

    The initialization guide is needed until the user confirms onboarding is complete.

    With repairable=True, Skill files that `ember upgrade` can put back do not raise either, so the
    workbench still opens; they are listed under "missing".
    """
    from .store import WorkspaceError
    with workspace._lock:
        required = [*CONTRACT_FILES, "skills/manifest.json", "skills/RESOLVER.md"]
        manifest = workspace._json("skills/manifest.json")
        from .onboarding_completion import PENDING, validate_completion
        if workspace._safe(PENDING).exists():
            raise WorkspaceError("初始化 Skill 清理尚未完成，请按原任务重试清理。", 409)
        registered = _registered(manifest)
        present = {name for name, _ in BUNDLED_SKILLS if workspace._safe(f".agents/skills/{name}").exists()}
        names = list(REQUIRED_SKILLS)
        if "onboarding_completion" in manifest:
            validate_completion(workspace, manifest["onboarding_completion"])
            if "ember-init" in present or "ember-init" in registered:
                raise WorkspaceError("初始化完成记录与现有 Skill 不一致。")
            init_route, init_root_route = init_routes(workspace.language)
            if init_route in workspace._text("skills/RESOLVER.md") or init_root_route in workspace._text("RESOLVER.md"):
                raise WorkspaceError("初始化 Skill 已清理，但路由尚未更新。")
        else:
            names.insert(0, "ember-init")
        names += [name for name in OPTIONAL_SKILLS if name in registered and name in present]
        for name in required:
            path = workspace._safe(name)
            if not path.is_file() or not path.stat().st_size:
                raise WorkspaceError(f"初始化契约缺失或为空：{name}", 404)
        extra = {"ember-init": ("SKILL.md", "scripts/bootstrap.py"), "ember-project": ("SKILL.md", "scripts/project.py")}
        files = [f".agents/skills/{name}/{relative}" for name in names for relative in extra.get(name, ("SKILL.md",))]
        missing = [path for path in files if not workspace._safe(path).is_file() or not workspace._safe(path).stat().st_size]
        if missing and not repairable:
            raise WorkspaceError(f"自带 Skill 缺少文件：{'、'.join(missing)}；运行 ember upgrade --rules-only 补回。", 404)
        for name in names:
            if not any(item.get("name") == name and item.get("path") == f".agents/skills/{name}/SKILL.md" for item in manifest.get("skills", []) if isinstance(item, dict)):
                if repairable and name in REQUIRED_SKILLS and name not in registered:
                    continue
                raise WorkspaceError(f"Skill 注册信息不完整：{name}")
        return {"version": __version__, "contract_files": len(required) + len(files), "skills": names, "missing": missing}
