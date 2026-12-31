"""Read-only playback of a local film run. Restrict HTTP requests to known outputs."""

from dataclasses import asdict
import os
from pathlib import Path
import re

if __package__:
    from . import film
else:
    import film


def snapshot(root):
    default = dict(phase="waiting", done=0, total=0, movies=[], active=False)
    if not (root / "manifest.json").is_file():
        return default
    plan = film.Plan(**film.read(root / "manifest.json")["plan"])
    current = (
        film.read(root / "status.json") if (root / "status.json").is_file() else {}
    )
    data = {**default, **current, "settings": asdict(plan)}
    data["movies"] = [
        name
        for name in film.movie_layouts(plan)
        if name in current.get("movies", [])
        and (root / (name + ".mp4")).is_file()
        and not (root / (name + ".mp4")).is_symlink()
    ]
    data["active"] = film.active(root) if os.name == "posix" else None
    return data


def byte_range(header, total):
    if not header:
        return 0, total - 1
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not m or not any(m.groups()):
        raise ValueError("One range expected")
    left, right = m.groups()
    start = int(left) if left else max(0, total - int(right))
    end = min(total - 1, int(right)) if left and right else total - 1
    if not 0 <= start <= end < total:
        raise ValueError("Range outside movie")
    return start, end


def movie(handler, root, path):
    name = path.removeprefix("/films/").removesuffix(".mp4")
    if path != "/films/" + name + ".mp4" or name not in film.movie_layouts(film.Plan()):
        handler.send_error(404)
        return
    source = root / (name + ".mp4")
    if (
        not source.is_file()
        or source.is_symlink()
        or name not in snapshot(root)["movies"]
    ):
        handler.send_error(404)
        return
    with source.open("rb") as f:
        length = f.seek(0, 2)
        request = handler.headers.get("Range")
        try:
            start, end = byte_range(request, length)
        except ValueError:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{length}")
            handler.end_headers()
            return
        handler.send_response(206 if request else 200)
        if request:
            handler.send_header("Content-Range", f"bytes {start}-{end}/{length}")
        handler.send_header("Content-Type", "video/mp4")
        handler.send_header("Content-Length", str(end - start + 1))
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Cache-Control", "no-store")
        handler.end_headers()
        f.seek(start)
        left = end - start + 1
        while left > 0:
            block = f.read(min(256 * 1024, left))
            if not block:
                break
            handler.wfile.write(block)
            left -= len(block)


def serve(handler, path):
    root = getattr(handler.server, "film_root", None) or film.DEFAULT
    try:
        if path == "/films":
            handler._send(
                200,
                Path(__file__).with_name("films.html").read_bytes(),
                "text/html; charset=utf-8",
            )
        elif path == "/api/films":
            handler._json(200, snapshot(root))
        else:
            movie(handler, root, path)
    except (BrokenPipeError, ConnectionResetError):
        pass
    except (OSError, KeyError, TypeError, ValueError):
        handler._json(400, {"error": "Cannot read this film directory."})
