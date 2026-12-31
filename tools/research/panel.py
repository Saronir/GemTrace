"""Inline the shared viewer controls so exported reports work without a server."""

from pathlib import Path


def panel(path, *, x_decimals=2):
    root = Path(__file__).parent
    html = path.read_text(encoding="utf8")
    for token, name in (("__JS__", "panel.js"), ("__CSS__", "panel.css")):
        html = html.replace(token + "\n", (root / name).read_text(encoding="utf8"))
    return html.replace("__X_DECIMALS__", str(x_decimals))
