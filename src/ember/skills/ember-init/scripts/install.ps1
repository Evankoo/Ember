# Get ready to install Ember on Windows, so the AI-guided install never stops for a missing Python.
#
#   powershell -ExecutionPolicy Bypass -c "iex ([Text.Encoding]::UTF8.GetString((iwr -UseBasicParsing https://github.com/Evankoo/Ember/releases/latest/download/install.ps1).RawContentStream.ToArray()).TrimStart([char]0xFEFF))"
#       (read as UTF-8 so the Chinese messages survive Windows PowerShell 5.1)
#       Find a Python 3.10+ (or put a separate Python 3.12 into ~\Ember\app\python), download the
#       latest ember-init-X.Y.Z.zip, check its SHA-256 and unpack it; then say what to tell your AI.
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Python
#       Only find or install that Python and print its path; ember-init uses this.
#
# Nothing outside ~\Ember\app\python and the unpacked folder is written: no system Python, no PATH
# change, no admin rights. uv, used once to fetch Python, is deleted afterwards. Sources: PyPI (then
# the Tsinghua mirror) for uv, python-build-standalone on GitHub (then npmmirror) for Python, GitHub
# (then ai.evan-manual.com) for Ember; each download is checked against its SHA-256.
param([switch]$Python, [string]$Workspace = "")

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$System = if ($Workspace) { $Workspace } elseif ($env:EMBER_HOME) { $env:EMBER_HOME } else { Join-Path $HOME "Ember" }
$App = Join-Path $System "app"

function Say($Text) { [Console]::Error.WriteLine($Text) }
function Fail($Text) { Say "余烬安装准备失败 / Ember setup failed: $Text"; exit 1 }

function Test-Suitable($Command, [string[]]$Prefix = @()) {
    try {
        & $Command @Prefix -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null | Out-Null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

function Find-Python {
    foreach ($candidate in Get-ChildItem -Path (Join-Path $App "python") -Filter "cpython-3.*" -Directory -ErrorAction SilentlyContinue) {
        $exe = Join-Path $candidate.FullName "python.exe"
        if ((Test-Path $exe) -and (Test-Suitable $exe)) { return $exe }
    }
    foreach ($version in "-3.13", "-3.12", "-3.11", "-3.10") {
        if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-Suitable "py" @($version))) {
            return (& py $version -c "import sys; print(sys.executable)").Trim()
        }
    }
    foreach ($name in "python3", "python") {
        $found = Get-Command $name -ErrorAction SilentlyContinue
        # The Microsoft Store placeholder under WindowsApps only opens the Store.
        if ($found -and $found.Source -notlike "*WindowsApps*" -and (Test-Suitable $found.Source)) {
            return (& $found.Source -c "import sys; print(sys.executable)").Trim()
        }
    }
    return $null
}

function Get-Uv($Folder) {
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "win_arm64" } else { "win_amd64" }
    foreach ($index in "https://pypi.org/simple/uv/", "https://pypi.tuna.tsinghua.edu.cn/simple/uv/") {
        try {
            $page = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 30 $index).Content
            $links = [regex]::Matches($page, "href=""([^""]*$arch\.whl)#sha256=([0-9a-f]+)""")
            if ($links.Count -eq 0) { continue }
            # Highest version, not the last link: a mirror may list files in name order (0.9.9 after 0.13.0).
            $link = $links | Sort-Object { [version]([regex]::Match($_.Groups[1].Value, "uv-(\d+\.\d+\.\d+)").Groups[1].Value) } | Select-Object -Last 1
            $url = $link.Groups[1].Value
            if ($url -notlike "http*") { $url = ([Uri]::new([Uri]$index, $url)).AbsoluteUri }
            $wheel = Join-Path $Folder "uv.zip"
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 300 $url -OutFile $wheel
            if ((Get-FileHash -Algorithm SHA256 $wheel).Hash.ToLower() -ne $link.Groups[2].Value) {
                Say "从 $index 下载的 uv 校验不符，换下一个来源 / checksum mismatch, trying the next source"; continue
            }
            Expand-Archive -Path $wheel -DestinationPath (Join-Path $Folder "wheel") -Force
            $uv = Get-ChildItem -Path (Join-Path $Folder "wheel") -Recurse -Filter "uv.exe" | Select-Object -First 1
            if ($uv) { return $uv.FullName }
        } catch { Say "从 $index 下载 uv 失败，换下一个来源 / trying the next source" }
    }
    Fail "没能下载 uv（PyPI 和清华镜像都不可用）/ could not download uv"
}

function Install-Python {
    Say "这台电脑没有 Python 3.10 或更新版本。"
    Say "现在把一份独立的 Python 3.12 装进 $App\python：不改动系统 Python，不改 PATH，删掉 $System 就一起删掉。"
    Say "No Python 3.10+ found. Installing a separate Python 3.12 into $App\python; the system Python and PATH are not changed."
    $work = Join-Path ([IO.Path]::GetTempPath()) ("ember-python-" + [Guid]::NewGuid())
    New-Item -ItemType Directory -Path $work | Out-Null
    try {
        $uv = Get-Uv $work
        New-Item -ItemType Directory -Force -Path $App | Out-Null
        $env:UV_NO_CONFIG = "1"; $env:UV_CACHE_DIR = Join-Path $work "cache"
        & $uv python install 3.12 --install-dir (Join-Path $App "python") --no-bin
        if ($LASTEXITCODE -ne 0) {
            Say "从 GitHub 下载 Python 失败，改用国内镜像 npmmirror 重试一次 / retrying with the npmmirror mirror"
            & $uv python install 3.12 --install-dir (Join-Path $App "python") --no-bin --mirror https://registry.npmmirror.com/-/binary/python-build-standalone
            if ($LASTEXITCODE -ne 0) { Fail "Python 3.12 安装失败 / Python 3.12 could not be installed" }
        }
    } finally { Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue }
}

$found = Find-Python
if (-not $found) {
    Install-Python
    $found = Find-Python
    if (-not $found) { Fail "装好后仍找不到 Python 3.12 / Python 3.12 not found after installing" }
}
if ($Python) { Write-Output $found; exit 0 }

Say "使用 Python：$found"
$env:PYTHONUTF8 = "1"
$fetch = @'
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
'@
$script = Join-Path ([IO.Path]::GetTempPath()) ("ember-fetch-" + [Guid]::NewGuid() + ".py")
[IO.File]::WriteAllText($script, $fetch, (New-Object Text.UTF8Encoding $false))
try { & $found $script; exit $LASTEXITCODE } finally { Remove-Item -Force $script -ErrorAction SilentlyContinue }
