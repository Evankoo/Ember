#!/bin/sh
# Get ready to install Ember on macOS or Linux, so the AI-guided install never stops for a missing Python.
#
#   curl -fsSL https://github.com/Evankoo/Ember/releases/latest/download/install.sh | sh
#       Find a Python 3.10+ (or put a separate Python 3.12 into ~/Ember/app/python), download the
#       latest ember-init-X.Y.Z.zip, check its SHA-256 and unpack it; then say what to tell your AI.
#   sh install.sh --python
#       Only find or install that Python and print its path; ember-init uses this.
#
# Nothing outside ~/Ember/app/python and the unpacked folder is written: no system Python, no PATH
# or shell profile change, no admin rights. uv, used once to fetch Python, is deleted afterwards.
# Sources: PyPI (then the Tsinghua mirror) for uv, python-build-standalone on GitHub (then npmmirror)
# for Python, GitHub (then ai.evan-manual.com) for Ember; each download is checked against its SHA-256.
set -eu

SYSTEM="${EMBER_HOME:-$HOME/Ember}"
APP="$SYSTEM/app"
ONLY_PYTHON=0
for argument in "$@"; do
  case "$argument" in
    --python) ONLY_PYTHON=1 ;;
    --workspace=*) SYSTEM="${argument#--workspace=}"; APP="$SYSTEM/app" ;;
    *) echo "用法 / usage: sh install.sh [--python] [--workspace=<系统目录>]" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*" >&2; }
fail() { say "余烬安装准备失败 / Ember setup failed: $*"; exit 1; }

suitable() {
  "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

find_python() {
  for candidate in "$APP"/python/cpython-3.*/bin/python3; do
    if [ -x "$candidate" ] && suitable "$candidate"; then printf '%s\n' "$candidate"; return 0; fi
  done
  for name in python3.13 python3.12 python3.11 python3.10 python3 python; do
    if command -v "$name" >/dev/null 2>&1 && suitable "$name"; then
      "$name" -c 'import sys; print(sys.executable)'; return 0
    fi
  done
  return 1
}

sha256() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1; else sha256sum "$1" | cut -d' ' -f1; fi
}

uv_wheel_pattern() {
  machine=$(uname -m)
  case "$(uname -s)" in
    Darwin)
      case "$machine" in
        arm64) echo 'macosx[^"]*arm64[^"]*\.whl' ;;
        *) echo 'macosx[^"]*x86_64[^"]*\.whl' ;;
      esac ;;
    Linux)
      case "$machine" in
        x86_64|amd64) echo 'manylinux[^"]*x86_64[^"]*\.whl' ;;
        aarch64|arm64) echo 'manylinux[^"]*aarch64[^"]*\.whl' ;;
        *) fail "不支持的处理器 / unsupported processor: $machine" ;;
      esac ;;
    *) fail "此脚本用于 macOS 和 Linux；Windows 请用 install.ps1 / use install.ps1 on Windows" ;;
  esac
}

fetch_uv() {
  # The newest uv wheel for this computer from a PyPI index; a wheel is a ZIP holding the uv program.
  folder="$1"
  pattern=$(uv_wheel_pattern)
  for index in https://pypi.org/simple/uv/ https://pypi.tuna.tsinghua.edu.cn/simple/uv/; do
    # Highest version, not the last link: a mirror may list files in name order (0.9.9 after 0.13.0).
    link=$(curl -fsSL --max-time 30 "$index" 2>/dev/null | grep -o "href=\"[^\"]*$pattern#sha256=[0-9a-f]*\"" \
      | sed 's/^href="//; s/"$//' | awk -F'/uv-' '{ split($2, v, "-"); print v[1] " " $0 }' \
      | sort -t. -k1,1n -k2,2n -k3,3n | tail -n 1 | cut -d' ' -f2-) || true
    [ -n "$link" ] || continue
    url=${link%%#*}
    expected=${link##*#sha256=}
    case "$url" in http*) ;; *) url="$index$url" ;; esac
    if curl -fsSL --max-time 300 "$url" -o "$folder/uv.whl" 2>/dev/null && [ "$(sha256 "$folder/uv.whl")" = "$expected" ]; then
      if command -v unzip >/dev/null 2>&1; then
        unzip -p "$folder/uv.whl" 'uv-*.data/scripts/uv' > "$folder/uv"
      elif command -v bsdtar >/dev/null 2>&1; then
        bsdtar -xOf "$folder/uv.whl" 'uv-*.data/scripts/uv' > "$folder/uv"
      else
        fail "需要 unzip 才能解开 uv；请先用系统包管理器安装 unzip / install unzip first"
      fi
      chmod +x "$folder/uv"
      return 0
    fi
    say "从 $index 下载 uv 失败或校验不符，换下一个来源 / trying the next source"
  done
  fail "没能下载 uv（PyPI 和清华镜像都不可用）/ could not download uv"
}

install_python() {
  say "这台电脑没有 Python 3.10 或更新版本。"
  say "现在把一份独立的 Python 3.12 装进 $APP/python：不改动系统 Python，不改 PATH，删掉 $SYSTEM 就一起删掉。"
  say "No Python 3.10+ found. Installing a separate Python 3.12 into $APP/python; the system Python and PATH are not changed."
  work=$(mktemp -d "${TMPDIR:-/tmp}/ember-python.XXXXXX")
  trap 'rm -rf "$work"' EXIT
  fetch_uv "$work"
  mkdir -p "$APP"
  if ! UV_NO_CONFIG=1 UV_CACHE_DIR="$work/cache" "$work/uv" python install 3.12 --install-dir "$APP/python" --no-bin >&2; then
    say "从 GitHub 下载 Python 失败，改用国内镜像 npmmirror 重试一次 / retrying with the npmmirror mirror"
    UV_NO_CONFIG=1 UV_CACHE_DIR="$work/cache" "$work/uv" python install 3.12 --install-dir "$APP/python" --no-bin \
      --mirror https://registry.npmmirror.com/-/binary/python-build-standalone >&2 || fail "Python 3.12 安装失败 / Python 3.12 could not be installed"
  fi
  rm -rf "$work"
  trap - EXIT
}

python=$(find_python) || { install_python; python=$(find_python) || fail "装好后仍找不到 Python 3.12 / Python 3.12 not found after installing"; }

if [ "$ONLY_PYTHON" = 1 ]; then
  printf '%s\n' "$python"
  exit 0
fi

say "使用 Python：$python"
"$python" - <<'PY'
import hashlib, io, json, pathlib, sys, urllib.request, zipfile

REPOSITORY, MIRROR = "Evankoo/Ember", "https://ai.evan-manual.com/ember/download"
HEADERS = {"User-Agent": "Ember-install"}  # The mirror refuses Python's default User-Agent.


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=120) as response:
        return response.read()


def from_github():
    release = json.loads(get(f"https://api.github.com/repos/{REPOSITORY}/releases/latest"))
    version = release["tag_name"].lstrip("v")
    name = f"ember-init-{version}.zip"
    asset = next(item for item in release["assets"] if item["name"] == name)
    return version, get(asset["browser_download_url"]), asset["digest"].removeprefix("sha256:")


def from_mirror():
    version = json.loads(get(f"{MIRROR}/latest.json"))["version"]
    name = f"ember-init-{version}.zip"
    sums = dict(reversed(line.split(maxsplit=1)) for line in get(f"{MIRROR}/v{version}/SHA256SUMS").decode().splitlines() if line.strip())
    return version, get(f"{MIRROR}/v{version}/{name}"), sums[name]


for label, source in (("GitHub", from_github), ("国内下载源", from_mirror)):
    try:
        version, data, digest = source()
    except Exception as error:
        print(f"{label} 不可用（{error}），换下一个来源", file=sys.stderr)
        continue
    if hashlib.sha256(data).hexdigest() != digest.strip().lower():
        sys.exit(f"从{label}下载的安装包与官方 SHA256 不一致，已停止 / checksum mismatch")
    home = pathlib.Path.home()
    folder = (home / "Downloads" if (home / "Downloads").is_dir() else home) / f"ember-init-{version}"
    if folder.exists():
        sys.exit(f"{folder} 已存在，未覆盖；删掉或改名后重试 / already exists")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(folder)
    skill = folder / "ember-init" / "SKILL.md"
    print(f"\n余烬 {version} 已下载并校验：{folder}")
    print("下一步：打开能读写本机文件的 AI 工具（Claude Code、Codex、OpenCode 等），把这句话发给它：\n")
    print(f"请读取 {skill}，按它一问一答帮我安装余烬。Python 用 {sys.executable}。\n")
    print(f"Ember {version} downloaded and verified. Next, tell an AI tool that can read and write local files:\n")
    print(f"Read {skill} and install Ember with me step by step. Use the Python at {sys.executable}.")
    break
else:
    sys.exit("GitHub 和国内下载源都连不上，没能下载余烬；稍后再试 / could not download Ember")
PY
