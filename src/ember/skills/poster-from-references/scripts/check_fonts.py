#!/usr/bin/env python3
"""Stop when poster HTML names a font that is not free for commercial use.

  check_fonts.py out/*.html

Every font named in the HTML must be in FREE, and either installed on this computer
or loaded by the page with @font-face; a missing one would silently be replaced by
a system font. sans-serif may only be the last fallback. Add a font to FREE only
after reading its official licence.
"""
import os
import re
import sys
from pathlib import Path

# Family name -> start of its file name. All are under the SIL Open Font License 1.1.
FREE = {
    "source han sans cn": "SourceHanSansCN",
    "source han sans sc": "SourceHanSansSC",
    "source han serif cn": "SourceHanSerifCN",
    "source han serif sc": "SourceHanSerifSC",
    "noto sans sc": "NotoSansSC",
    "noto serif sc": "NotoSerifSC",
    "noto sans cjk sc": "NotoSansCJK",
    "noto serif cjk sc": "NotoSerifCJK",
    "lxgw wenkai": "LXGWWenKai",
}
HOME = Path.home()
FONT_DIRS = [
    HOME / "Library/Fonts", Path("/Library/Fonts"),
    HOME / ".local/share/fonts", HOME / ".fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
    *(Path(os.environ[name]) / folder for name, folder in (("WINDIR", "Fonts"), ("LOCALAPPDATA", "Microsoft/Windows/Fonts"))
      if os.environ.get(name)),
]
KEYWORDS = {"sans-serif", "serif", "inherit", "initial"}


def named_fonts(text):
    # Nested srcdoc pages keep their quotes escaped.
    text = text.replace("&#x27;", "'").replace("&#39;", "'").replace("&quot;", '"').replace("&amp;", "&")
    for prop, value in re.findall(r"(font(?:-family)?)\s*[:=]\s*([^;}<>]+)", text):
        if prop == "font":  # shorthand: families follow the size
            size = re.search(r"\d[\w.%]*(?:\s*/\s*[\w.%]+)?\s+(?=['\"A-Za-z])", value)
            if not size:
                continue
            value = value[size.end():]
        for name in value.split(","):
            name = re.sub(r"!important", "", name).strip().strip("'\"").strip()
            name = re.split(r"['\"]", name)[0].strip()
            if name and name.lower() not in KEYWORDS:
                yield name


def installed(start):
    return any(path.suffix.lower() in {".otf", ".ttf", ".ttc"} for folder in FONT_DIRS if folder.is_dir()
               for path in folder.rglob(start + "*"))


def problems(path):
    text = path.read_text(encoding="utf-8")
    bundled = {name.lower() for block in re.findall(r"@font-face\s*{[^}]*}", text) for name in named_fonts(block)}
    names = set(named_fonts(text))
    if not names:
        yield "names no font, so a system font would be used"
    for name in sorted(names):
        start = FREE.get(name.lower())
        if not start:
            yield f"{name}: not on the list of fonts free for commercial use"
        elif name.lower() not in bundled and not installed(start):
            yield f"{name}: not installed here, so a system font would replace it"


def main():
    paths = [Path(item) for item in sys.argv[1:]]
    if not paths:
        sys.exit(__doc__)
    bad = [f"{path}: {line}" for path in paths for line in problems(path)]
    print("\n".join(bad) or f"Fonts OK: {len(paths)} file(s)")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
