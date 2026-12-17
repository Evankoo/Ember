#!/usr/bin/env python3
"""Record the SHA-256 of every rule file and bundled Skill file as released, per workspace language.

`ember upgrade` replaces a copy in a user's system directory only when it is byte-for-byte one of
these released versions; anything else may hold the user's own edits and is left in place.

    python tools/upgrade_fingerprints.py                 # add this checkout's files (run before each release)
    python tools/upgrade_fingerprints.py --repo <git>    # also add every v* tag of an open-source checkout
    python tools/upgrade_fingerprints.py --check         # fail unless this checkout's files are recorded
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ember.upgrade import FINGERPRINTS, LANGUAGES, official_files  # noqa: E402


def package_hashes(package: Path) -> dict[str, dict[str, set[str]]]:
    """{language: {workspace path: {sha256}}} for one release's ember package folder."""
    result = {}
    for language in LANGUAGES:
        paths = result.setdefault(language, {})
        for path, variants in official_files(language, package, every_variant=True).items():
            paths.setdefault(path, set()).update(hashlib.sha256(data).hexdigest() for data in variants)
    return result


def tagged_hashes(repo: Path) -> dict[str, dict[str, set[str]]]:
    merged: dict[str, dict[str, set[str]]] = {}
    tags = subprocess.run(["git", "-C", str(repo), "tag", "--list", "v*"], capture_output=True, text=True, check=True).stdout.split()
    for tag in tags:
        with tempfile.TemporaryDirectory(prefix="ember-fingerprints-") as folder:
            archive = subprocess.run(["git", "-C", str(repo), "archive", tag, "src/ember/templates", "src/ember/skills"],
                                     capture_output=True)
            if archive.returncode:
                continue  # A tag from before the package had these folders.
            subprocess.run(["tar", "-x", "-C", folder], input=archive.stdout, check=True)
            merge(merged, package_hashes(Path(folder) / "src" / "ember"))
    return merged


def merge(into: dict, more: dict) -> dict:
    for language, paths in more.items():
        for path, hashes in paths.items():
            into.setdefault(language, {}).setdefault(path, set()).update(hashes)
    return into


def load() -> dict:
    stored = json.loads(FINGERPRINTS.read_text(encoding="utf-8")) if FINGERPRINTS.exists() else {}
    return {language: {path: set(hashes) for path, hashes in stored.get(language, {}).items()} for language in LANGUAGES}


def save(data: dict) -> None:
    ordered = {"schema": 1, **{language: {path: sorted(hashes) for path, hashes in sorted(data.get(language, {}).items())}
                               for language in LANGUAGES}}
    FINGERPRINTS.write_text(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="记录规则文件与自带 Skill 的官方版本指纹，供 ember upgrade 判断用户是否改过")
    parser.add_argument("--repo", type=Path, help="带 v* 标签的开源版 git 仓库")
    parser.add_argument("--check", action="store_true", help="只检查当前源码的文件是否都已记录")
    args = parser.parse_args(argv)
    stored, current = load(), package_hashes(ROOT / "src" / "ember")
    if args.check:
        missing = [f"{language}:{path}" for language, paths in current.items() for path, hashes in paths.items()
                   if not hashes <= stored.get(language, {}).get(path, set())]
        for item in missing:
            print(f"未记录：{item}")
        if missing:
            print("运行 python tools/upgrade_fingerprints.py 记录当前版本后再发布。")
        return 1 if missing else 0
    merge(stored, current)
    if args.repo:
        merge(stored, tagged_hashes(args.repo))
    save(stored)
    print(f"已写入 {FINGERPRINTS.relative_to(ROOT)}：" + "，".join(
        f"{language} {sum(map(len, stored[language].values()))} 个指纹" for language in LANGUAGES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
