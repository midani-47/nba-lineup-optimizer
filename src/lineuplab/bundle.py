"""Put the whole app into one HTML file that opens with a double click.

Browsers refuse to load modules and data files from a local folder, so the single file carries
everything inside: styles, fonts, code and data. Only the portraits of the players come from the
league's server; without a connection the app shows their shots on a court instead. The code is
not minified. Every module keeps its own scope as a function that returns its exports, in the
order in which they need each other.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path

from .config import ROOT, WEB

TARGET = ROOT / "dist" / "lineup-optimizer.html"
DATA = ("league", "evidence", "history", "shots")
FONTS = ("archivo", "noto-serif-display")

IMPORT = re.compile(r"^import\s+(?:\*\s+as\s+(\w+)|\{([^}]*)\})\s+from\s+'\./(\w+)\.js';\n", re.M)
EXPORT = re.compile(r"^export\s+((?:async\s+)?(?:function|const|class)\s+([\w$]+))", re.M)


def _module(name: str, folder: Path) -> tuple[str, list[str]]:
    """One module as a function that returns its exports, and the modules it needs."""
    code = (folder / f"{name}.js").read_text()
    needs = [m.group(3) for m in IMPORT.finditer(code)]

    def bring(m: re.Match) -> str:
        whole, some, source = m.groups()
        return f"const {whole or '{ ' + some.strip().replace(' as ', ': ') + ' }'} = modules.{source};\n"

    names = [m.group(2) for m in EXPORT.finditer(code)]
    code = EXPORT.sub(r"\1", IMPORT.sub(bring, code))
    if left := re.search(r"^(?:import|export)\b.*", code, re.M):
        raise ValueError(f"{name}.js uses a form the bundler does not know: {left.group(0)}")
    return f"modules.{name} = (() => {{\n{code}\nreturn {{ {', '.join(names)} }};\n}})();\n", needs


def javascript(entry: str = "app", folder: Path = WEB / "js") -> str:
    done: dict[str, str] = {}

    def add(name: str, above: tuple[str, ...] = ()) -> None:
        if name in above:
            raise ValueError(f"circular import: {' > '.join((*above, name))}")
        if name in done:
            return
        code, needs = _module(name, folder)
        for need in needs:
            add(need, (*above, name))
        done[name] = code

    add(entry)
    # a closing tag inside a string would end the script element
    return "const modules = {};\n" + "\n".join(done.values()).replace("</script", "<\\/script")


def styles(web: Path = WEB) -> str:
    css = (web / "css" / "app.css").read_text()
    for name in FONTS:
        font = base64.b64encode((web / "fonts" / f"{name}.woff2").read_bytes()).decode()
        css = css.replace(f"../fonts/{name}.woff2", f"data:font/woff2;base64,{font}")
    return css


def page(web: Path = WEB) -> str:
    def swap(html: str, old: str, new: str) -> str:
        """Replace one element; `...` in `old` stands for any other attributes."""
        found = re.findall(re.escape(old).replace(re.escape("..."), "[^>]*"), html)
        if len(found) != 1:
            raise ValueError(f"index.html should contain this exactly once: {old}")
        return html.replace(found[0], new)

    data = "\n".join(
        f'<script type="application/json" id="data-{name}">'
        + (web / "data" / f"{name}.json").read_text().replace("<", "\\u003c")
        + "</script>"
        for name in DATA
    )
    html = (web / "index.html").read_text()
    for name in FONTS:
        html = swap(html, f'<link rel="preload" href="fonts/{name}.woff2"...>\n', "")
    html = swap(html, '<link rel="stylesheet" href="css/app.css">', f"<style>\n{styles(web)}</style>")
    return swap(
        html, '<script type="module" src="js/app.js"...></script>',
        f'{data}\n<script type="module">\n{javascript(folder=web / "js")}</script>',
    )  # fmt: skip


def build(target: Path = TARGET) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page())
    return target
