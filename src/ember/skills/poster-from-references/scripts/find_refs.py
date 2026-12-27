#!/usr/bin/env python3
"""Search design sites through ego-browser and build numbered contact sheets.

  find_refs.py search --out DIR --query armknot="rope knot poster" \
      --query zcool:cntype="<Chinese words>" --query fonts:type="event poster"
  find_refs.py pick   --out DIR armknot:3 cntype:7

Without a prefix a query goes to Pinterest; "zcool:" asks ZCOOL and "fonts:" asks
Fonts In Use. search saves <key>.json (page link, picture link, description) and
<key>.png (numbered sheet). pick saves the chosen pictures as pick-<key>-<n>.jpg
and notes their sources in sources.md. The pictures belong to their makers: they
are for looking at only. Needs ego-browser signed in to Pinterest, and Pillow.
Without ego-browser, save screenshots with any browser and write sources.md by hand.
"""
import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("Pillow is missing. Ask the user, then install it for this Python (a separate virtual environment is fine): python -m pip install pillow")

SPACE = "poster references"
SITES = {
    "pinterest": {
        "url": "https://www.pinterest.com/search/pins/?q=",
        "card": 'a[href*="/pin/"]',
        "host": "https://i.pinimg.com/",
    },
    # ZCOOL cards open by script and carry no work link, so keep the author's page.
    "zcool": {
        "url": "https://www.zcool.com.cn/search/content?word=",
        "card": '[role="button"][aria-label]',
        "host": "https://img.zcool.cn/",
    },
    "fonts": {
        "url": "https://fontsinuse.com/search?terms=",
        "card": 'a[href*="/uses/"]',
        "host": "https://assets.fontsinuse.com/",
    },
}
JS = """
const SPACE = %(space)s, jobs = %(jobs)s;
const old = (await listTaskSpaces()).find(s => s.name === SPACE);
const task = !old ? await createTaskSpace(SPACE) : await useTaskSpace(SPACE);
const page = await task.newPage();
const { targetInfo } = await page.cdp("Target.getTargetInfo");
await page.cdp("Browser.setPermission", { permission: { name: "notifications" }, setting: "denied", origin: "https://www.pinterest.com", browserContextId: targetInfo.browserContextId });
for (const { key, q, site, url, card, host } of jobs) {
  try { await page.goto(url + encodeURIComponent(q), { timeout: 30000 }); } catch (e) {}
  try { await page.waitForFunction(({ card, host }) => [...document.querySelectorAll(card)].filter(c => [...c.querySelectorAll("img")].some(i => i.src.startsWith(host))).length > 8, { card, host }, { timeout: 15000 }); } catch (e) {}
  // Pinterest only keeps the visible rows in the page, so collect while scrolling.
  const found = await page.evaluate(async ({ card, host }) => {
    const seen = new Map();
    for (let step = 0; step < 8 && seen.size < 30; step++) {
      for (const c of document.querySelectorAll(card)) {
        const i = [...c.querySelectorAll("img")].find(i => i.src.startsWith(host) && i.naturalWidth > 100);
        if (!i) continue;
        const link = c.href || c.querySelector('a[href*="/u/"]')?.href || location.href, id = c.href ? link.split("?")[0] : i.src.split("?")[0];
        if (!seen.has(id)) seen.set(id, { url: link.split("?utm")[0], img: i.src, alt: (i.alt || c.ariaLabel || "").replace(/<[^>]+>/g, "").replace("This may contain: ", "").slice(0, 100) });
      }
      scrollBy(0, innerHeight * 0.8);
      await new Promise(r => setTimeout(r, 900));
    }
    return { login: /Log in to discover|Welcome to Pinterest/.test(document.body.innerText), pins: [...seen.values()].slice(0, 30) };
  }, { card, host });
  console.log("REFS" + JSON.stringify({ key, q, site, ...found }));
}
"""


def run_browser(script):
    program = shutil.which("ego-browser")
    if not program:
        sys.exit("ego-browser is not installed. Use any browser instead: save screenshots into the ref folder and write the page links in sources.md")
    done = subprocess.run([program, "nodejs"], input=script, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stdout + done.stderr


def fetch(url):
    if not url.startswith(tuple(site["host"] for site in SITES.values())):
        raise ValueError(f"unexpected picture host: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=25) as reply:
        return Image.open(io.BytesIO(reply.read())).convert("RGB")


def sheet(pins, path):
    cols, w, h = 6, 236, 340
    page = Image.new("RGB", (cols * (w + 10), ((len(pins) - 1) // cols + 1) * (h + 10)), "white")
    draw = ImageDraw.Draw(page)
    for n, pin in enumerate(pins):
        x, y = n % cols * (w + 10), n // cols * (h + 10)
        try:
            picture = fetch(pin["img"])
            picture.thumbnail((w, h))
            page.paste(picture, (x, y))
        except Exception as error:  # one bad picture must not lose the sheet
            draw.text((x + 40, y + 40), type(error).__name__, fill="red")
        draw.rectangle((x, y, x + 26, y + 16), fill="black")
        draw.text((x + 5, y + 2), str(n + 1), fill="white")
    page.save(path)


def search(out, pairs):
    queries = {}
    jobs = []
    for pair in pairs:
        key, _, text = pair.partition("=")
        site, colon, rest = key.partition(":")
        site, key = (site, rest) if colon else ("pinterest", key)
        if site not in SITES:
            sys.exit(f"unknown site {site}, use one of: {', '.join(SITES)}")
        if not re.fullmatch(r"[\w-]+", key) or not text:
            sys.exit(f"--query wants key=words, got: {pair}")
        if key in queries:
            sys.exit(f"key used twice: {key}")
        queries[key] = text
        jobs.append({"key": key, "q": text, "site": site, **SITES[site]})
    out.mkdir(parents=True, exist_ok=True)
    output = run_browser(JS % {"space": json.dumps(SPACE), "jobs": json.dumps(jobs, ensure_ascii=False)})
    results = [json.loads(line[4:]) for line in output.splitlines() if line.startswith("REFS")]
    if not results:
        sys.exit("no results from ego-browser:\n" + output[-1500:])
    for result in results:
        key = result["key"]
        (out / f"{key}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        if result["pins"]:
            sheet(result["pins"], out / f"{key}.png")
        note = "  LOGIN WALL: ask the user to sign in to Pinterest in ego" if result["login"] else ""
        print(f"{key}: {len(result['pins'])} pictures -> {out / (key + '.png')}{note}")
    run_browser(f"const t = await useTaskSpace({json.dumps(SPACE)}); await t.finish({{ keep: [] }});")
    missing = set(queries) - {r["key"] for r in results if r["pins"]}
    if missing:
        sys.exit("nothing found for: " + ", ".join(sorted(missing)))


def pick(out, choices):
    for choice in choices:
        key, _, number = choice.rpartition(":")
        pin = json.loads((out / f"{key}.json").read_text(encoding="utf-8"))["pins"][int(number) - 1]
        path = out / f"pick-{key}-{number}.jpg"
        fetch(re.sub(r"/\d+x\d*/", "/736x/", pin["img"], count=1)).save(path, quality=92)
        with (out / "sources.md").open("a", encoding="utf-8") as notes:
            notes.write(f"- {path.name}: {pin['alt'] or 'untitled'} {pin['url']}\n")
        print(path, pin["url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("search")
    one.add_argument("--out", type=Path, required=True)
    one.add_argument("--query", action="append", required=True, metavar="KEY=WORDS")
    two = commands.add_parser("pick")
    two.add_argument("--out", type=Path, required=True)
    two.add_argument("choices", nargs="+", metavar="KEY:NUMBER")
    args = parser.parse_args()
    search(args.out, args.query) if args.command == "search" else pick(args.out, args.choices)


if __name__ == "__main__":
    main()
