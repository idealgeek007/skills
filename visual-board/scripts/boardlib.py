"""Core of the visual board: one locked, atomic write path shared by board.py (agent CLI)
and serve.py (human browser). Every change is an operation; nothing writes the whole file
from outside. Stdlib only."""
import contextlib
import datetime as _dt
import fcntl
import json
import os
import shutil
import urllib.parse
import urllib.request

SCHEMA_VERSION = 1
BOARD_FILE = "board.json"
LOCK_FILE = ".board.lock"
ASSETS = "assets"

CARD_W, CARD_H = 300, 380
NOTE_W, NOTE_H = 300, 180
COMMENT_W, COMMENT_H = 240, 120
GAP_X, GAP_Y, ROW_GAP = 40, 40, 160

KINDS = {"concept", "reference", "attempt", "mockup", "final", "note", "reply", "done", "comment",
         "entity", "component", "zone"}
EDGE_STYLES = {"solid", "dashed", "thread"}
DEFAULT_TAB = {"id": "main", "title": "Board"}
STATUSES = {"proposed", "picked", "rejected", "done", None}
# Raster images only. SVG/HTML can carry script that would run on the board's origin.
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".webp": "image/webp"}


def sniff_image(path):
    """Return the true extension from magic bytes, or raise. Never trust names or headers."""
    with open(path, "rb") as f:
        h = f.read(16)
    if h.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if h.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return ".webp"
    raise ValueError(f"not a PNG/JPEG/GIF/WebP image: {path} (render SVG/HTML to PNG first)")


def safe_url(u):
    """Only http(s) links are stored; anything else (javascript:, data:) is refused."""
    if not u:
        return u
    if urllib.parse.urlparse(str(u)).scheme not in ("http", "https"):
        raise ValueError(f"source_url must be http(s): {u}")
    return str(u)


HUMAN_OPS = {"add_comment", "update_comment", "move", "set_status", "resolve"}


def now():
    return _dt.datetime.now().isoformat(timespec="seconds")


def find_board(start=None):
    """Walk up from start looking for a .board directory."""
    d = os.path.abspath(start or os.getcwd())
    while True:
        cand = os.path.join(d, ".board")
        if os.path.isfile(os.path.join(cand, BOARD_FILE)):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def empty_board(title):
    return {
        "schema_version": SCHEMA_VERSION,
        "title": title,
        "tabs": [dict(DEFAULT_TAB)],
        "rev": 0,
        "agent_seen_rev": 0,
        "next_id": 1,
        "rows": [],
        "nodes": [],
        "edges": [],
        "created_at": now(),
    }


def init_board(board_dir, title):
    os.makedirs(os.path.join(board_dir, ASSETS), exist_ok=True)
    path = os.path.join(board_dir, BOARD_FILE)
    if os.path.exists(path):
        return False
    _write(board_dir, empty_board(title))
    gi = os.path.join(board_dir, ".gitignore")
    if not os.path.exists(gi):
        with open(gi, "w") as f:
            f.write(".board.lock\nserver.json\nserver.log\n")
    return True


def load(board_dir):
    with open(os.path.join(board_dir, BOARD_FILE)) as f:
        return normalize(json.load(f))


def normalize(board):
    """Older boards have no tabs: everything belongs to the first tab."""
    if not board.get("tabs"):
        board["tabs"] = [dict(DEFAULT_TAB)]
    first = board["tabs"][0]["id"]
    for r in board["rows"]:
        r.setdefault("tab", first)
    for n in board["nodes"]:
        n.setdefault("tab", first)
    return board


def tab_by_id(board, tid):
    for t in board["tabs"]:
        if t["id"] == tid:
            return t
    return None


def _tab_of(board, op, *anchors):
    """Tab for a new thing: explicit op tab, else the first anchor's tab, else the first tab."""
    if op.get("tab"):
        if not tab_by_id(board, op["tab"]):
            raise ValueError(f"no tab {op['tab']}")
        return op["tab"]
    for a in anchors:
        if a and a.get("tab"):
            return a["tab"]
    return board["tabs"][0]["id"]


def _color(v):
    v = str(v or "")
    if v and not (v.startswith("#") and len(v) in (4, 7) and all(c in "0123456789abcdefABCDEF" for c in v[1:])):
        raise ValueError(f"color must be #rgb or #rrggbb: {v}")
    return v


def _tags(v):
    if not v:
        return []
    if isinstance(v, str):
        v = [t.strip() for t in v.split(",")]
    return [str(t)[:40] for t in v if str(t).strip()][:8]


def _fields(v):
    """Entity fields: [{name, type, pk, fk, note}]."""
    out = []
    for f in v or []:
        if isinstance(f, str):
            f = {"name": f}
        out.append({"name": str(f.get("name", ""))[:60], "type": str(f.get("type", ""))[:40],
                    "pk": bool(f.get("pk")), "fk": str(f.get("fk", ""))[:60], "note": str(f.get("note", ""))[:80]})
    return out


def _write(board_dir, board):
    path = os.path.join(board_dir, BOARD_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(board, f, indent=1, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


@contextlib.contextmanager
def locked(board_dir):
    with open(os.path.join(board_dir, LOCK_FILE), "a+") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            board = load(board_dir)
            yield board
            _write(board_dir, board)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


# ---------- helpers ----------

def node_by_id(board, nid):
    for n in board["nodes"]:
        if n["id"] == nid:
            return n
    return None


def row_by_id(board, rid):
    for r in board["rows"]:
        if r["id"] == rid:
            return r
    return None


def _new_id(board, prefix):
    i = board["next_id"]
    board["next_id"] = i + 1
    return f"{prefix}{i}"


def _bump(board):
    board["rev"] += 1
    return board["rev"]


def _touch(board, node):
    node["updated_rev"] = board["rev"]
    node["updated_at"] = now()


def _bottom(board, tab):
    ys = [n["y"] + n.get("height", CARD_H) for n in board["nodes"] if n.get("tab") == tab]
    ys += [r["y"] + CARD_H for r in board["rows"] if r.get("tab") == tab]
    return max(ys) if ys else None


def _collides(board, x, y, w, h, skip=None, row=None, tab=None):
    """First node overlapping the rectangle. With row set, only that row's nodes count:
    other rows get pushed out of the way by reflow_rows instead. Zones never collide."""
    for n in board["nodes"]:
        if n is skip or (row and n.get("row") != row) or n.get("kind") == "zone":
            continue
        if tab and n.get("tab") != tab:
            continue
        nh = n.get("height", CARD_H)
        if n["x"] < x + w and x < n["x"] + n.get("width", CARD_W) and n["y"] < y + h and y < n["y"] + nh:
            return n
    return None


def _place_in_row(board, row, w, h):
    members = [n for n in board["nodes"] if n.get("row") == row["id"] and n["kind"] != "comment"]
    x = max((n["x"] + n.get("width", CARD_W) for n in members), default=-GAP_X) + GAP_X
    return x, row["y"]


def _place_under(board, anchor, w, h):
    """Below anchor; step down past anything the full new rectangle would overlap."""
    x = anchor["x"]
    y = anchor["y"] + anchor.get("height", CARD_H) + GAP_Y
    row, tab = anchor.get("row"), anchor.get("tab")
    hit = _collides(board, x, y, w, h, anchor, row, tab)
    while hit:
        y = hit["y"] + hit.get("height", CARD_H) + GAP_Y
        hit = _collides(board, x, y, w, h, anchor, row, tab)
    return x, y


def _place_right_of(board, anchor, w, h):
    x = anchor["x"] + anchor.get("width", CARD_W) + GAP_X
    y = anchor["y"]
    row, tab = anchor.get("row"), anchor.get("tab")
    hit = _collides(board, x, y, w, h, anchor, row, tab)
    while hit:
        x = hit["x"] + hit.get("width", CARD_W) + GAP_X
        hit = _collides(board, x, y, w, h, anchor, row, tab)
    return x, y


def reflow_rows(board):
    """Keep rows stacked: if a row's cards grow down into the next row, push that row
    (and every node in it) down. Rows only ever move down, never up."""
    for tab in {r.get("tab") for r in board["rows"]}:
        _reflow_tab(board, sorted((r for r in board["rows"] if r.get("tab") == tab), key=lambda r: r["y"]))


def _reflow_tab(board, rows):
    for prev, cur in zip(rows, rows[1:]):
        members = [n for n in board["nodes"] if n.get("row") == prev["id"]]
        bottom = max((n["y"] + n.get("height", CARD_H) for n in members), default=prev["y"] + CARD_H)
        need = bottom + ROW_GAP
        if cur["y"] < need:
            delta = need - cur["y"]
            cur["y"] += delta
            for n in board["nodes"]:
                if n.get("row") == cur["id"]:
                    n["y"] += delta


def fetch_url(src):
    """Download an image URL to a temp file (outside the board lock). Returns the temp path."""
    import tempfile
    req = urllib.request.Request(src, headers={"User-Agent": "visual-board/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        ctype = r.headers.get("Content-Type", "")
        if not ctype.startswith("image/"):
            raise ValueError(f"not an image ({ctype or 'no content-type'}): {src}")
        fd, tmp = tempfile.mkstemp(suffix=".download")
        with os.fdopen(fd, "wb") as f:
            shutil.copyfileobj(r, f)
    try:
        sniff_image(tmp)
    except ValueError:
        os.remove(tmp)
        raise
    return tmp


def import_asset(board_dir, nid, src):
    """Copy a local image file into assets/. Returns the board-relative path. URLs must be
    fetched first with fetch_url (apply_op does this before taking the lock)."""
    if not src:
        return None
    if src.startswith(ASSETS + "/") and os.path.isfile(os.path.join(board_dir, src)):
        sniff_image(os.path.join(board_dir, src))
        return src
    if urllib.parse.urlparse(src).scheme in ("http", "https"):
        raise ValueError("internal: URL not prefetched")
    src = os.path.expanduser(src)
    if not os.path.isfile(src):
        raise ValueError(f"image not found: {src}")
    ext = sniff_image(src)  # extension comes from the bytes, not the filename
    dest = os.path.join(ASSETS, f"{nid}{ext}")
    shutil.copyfile(src, os.path.join(board_dir, dest))
    return dest


def estimate_height(w, has_img, fields):
    if fields.get("kind") == "entity":  # header 32 + 21 per field row + wrapped note (16px lines)
        per = max(10, int((w - 20) / 6.4))
        note = fields.get("text") or ""
        lines = sum(max(1, -(-len(p) // per)) for p in note.split("\n")) if note else 0
        return 34 + len(fields.get("fields") or []) * 21 + (lines * 16 + 14 if lines else 4)
    """Card height the viewer will need: image box (4:3) + wrapped text lines. Keep in sync
    with viewer CSS (13px text, ~7px per char, 18px line height, 12px padding)."""
    per_line = max(10, int((w - 24) / 7))
    lines = 0
    if fields.get("key") and fields.get("kind") in ("component", "note"):
        # map cards use an 18px title (viewer: #world.map), so it stays readable at the fit zoom
        tl = sum(max(1, -(-len(p) // max(8, int((w - 24) / 10.5)))) for p in str(fields.get("title") or "x").split("\n"))
        lines = 0
        for k in ("text",):
            v = fields.get(k) or ""
            for para in str(v).split("\n"):
                lines += max(1, -(-len(para) // per_line)) if v else 0
        return max(24 + tl * 24 + lines * 18 + 10 + (24 if fields.get("tags") else 0), 64)
    for k in ("title", "text", "risk", "attribution", "license"):
        v = fields.get(k) or ""
        for para in str(v).split("\n"):
            lines += max(1, -(-len(para) // per_line)) if v else 0
    for p in fields.get("paths") or []:
        lines += max(1, -(-len(p) // per_line))
    h = 24 + lines * 18 + 10
    if fields.get("fields"):
        h += 14 + len(fields["fields"]) * 20
    if fields.get("tags"):
        h += 24
    if has_img:
        h += int(w * 0.75) + 8
    elif fields.get("kind") not in ("component", "zone"):
        h += 24  # room for the kind/status badge (component cards have none)
    return max(h, 80)


# ---------- operations ----------

def apply_op(board_dir, op, author):
    """Apply one operation under the lock. author is 'agent' or 'human'. Returns a result dict."""
    name = op.get("op")
    if author == "human" and name not in HUMAN_OPS:
        raise ValueError(f"op not allowed from browser: {name}")
    fn = OPS.get(name)
    if not fn:
        raise ValueError(f"unknown op: {name}")
    tmp = None
    srcs = [op] + ([op["fields"]] if isinstance(op.get("fields"), dict) else [])
    for holder in srcs:
        v = holder.get("src")
        if isinstance(v, str) and urllib.parse.urlparse(v).scheme in ("http", "https"):
            tmp = holder["src"] = fetch_url(v)
    try:
        with locked(board_dir) as board:
            _bump(board)
            result = fn(board_dir, board, op, author)
            reflow_rows(board)
            result["rev"] = board["rev"]
            return result
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def op_add_row(board_dir, board, op, author):
    tab = _tab_of(board, op)
    rid = _new_id(board, "r")
    bottom = _bottom(board, tab)
    y = 0 if bottom is None else bottom + ROW_GAP
    board["rows"].append({"id": rid, "tab": tab, "title": op["title"], "axis": op.get("axis", ""), "y": y,
                          "created_rev": board["rev"]})
    return {"id": rid}


def op_add_tab(board_dir, board, op, author):
    tid = str(op.get("id") or _new_id(board, "t"))
    if not tid.replace("-", "").replace("_", "").isalnum():
        raise ValueError("tab id: letters, digits, - and _ only")
    if tab_by_id(board, tid):
        raise ValueError(f"tab {tid} exists")
    board["tabs"].append({"id": tid, "title": str(op.get("title") or tid)})
    return {"id": tid}


def op_update_tab(board_dir, board, op, author):
    t = tab_by_id(board, op["id"])
    if not t:
        raise ValueError(f"no tab {op['id']}")
    if op.get("title"):
        t["title"] = str(op["title"])
    return {"id": t["id"]}


def op_update_row(board_dir, board, op, author):
    r = row_by_id(board, op["id"])
    if not r:
        raise ValueError(f"no row {op['id']}")
    for k in ("title", "axis"):
        if op.get(k) is not None:
            r[k] = str(op[k])
    return {"id": r["id"]}


def op_add_node(board_dir, board, op, author):
    kind = op.get("kind", "concept")
    if kind not in KINDS - {"comment"}:
        raise ValueError(f"kind must be one of {sorted(KINDS - {'comment'})}")
    for k in ("x", "y", "width", "height"):
        if op.get(k) is not None:
            op[k] = int(op[k])
    row = row_by_id(board, op["row"]) if op.get("row") else None
    if op.get("row") and not row:
        raise ValueError(f"no row {op['row']}")
    anchor = None
    for key in ("under", "right_of"):
        if op.get(key):
            anchor = node_by_id(board, op[key])
            if not anchor:
                raise ValueError(f"no node {op[key]}")
    for parent in op.get("from") or []:
        if not node_by_id(board, parent):
            raise ValueError(f"no node {parent}")
    nid = _new_id(board, "n")
    src = import_asset(board_dir, nid, op.get("src"))
    has_img = bool(src)
    w = op.get("width") or (CARD_W if has_img else NOTE_W)
    h = op.get("height") or estimate_height(w, has_img, op)
    if op.get("x") is not None and op.get("y") is not None:
        x, y = op["x"], op["y"]
    elif op.get("under"):
        x, y = _place_under(board, anchor, w, h)
    elif op.get("right_of"):
        x, y = _place_right_of(board, anchor, w, h)
    elif row:
        x, y = _place_in_row(board, row, w, h)
    else:
        b = _bottom(board, _tab_of(board, op, row, anchor))
        x, y = 0, (0 if b is None else b + ROW_GAP)
    if not row and anchor:
        row = row_by_id(board, anchor.get("row"))
    tab = _tab_of(board, op, row, anchor)
    paths = op.get("paths")
    if isinstance(paths, str):
        paths = [p.strip() for p in paths.split(",") if p.strip()]
    node = {
        "id": nid, "tab": tab, "type": "image" if has_img else "text", "kind": kind,
        "x": x, "y": y, "width": w, "height": h,
        "row": row["id"] if row else None,
        "title": op.get("title", ""), "text": op.get("text", ""), "risk": op.get("risk", ""),
        "src": src, "author": author,
        "status": op.get("status", "proposed" if kind in ("concept", "attempt", "mockup") else None),
        "pinned": False, "created_rev": board["rev"], "created_at": now(),
    }
    if node["status"] not in STATUSES:
        raise ValueError(f"bad status {node['status']}")
    if paths:
        node["paths"] = paths
    _apply_rich(node, op)
    for k in ("source_url", "license", "attribution", "prompt", "tool", "reply_to", "target"):
        if op.get(k):
            node[k] = safe_url(op[k]) if k == "source_url" else str(op[k])
    _touch(board, node)
    board["nodes"].append(node)
    for parent in op.get("from") or []:
        board["edges"].append({"id": _new_id(board, "e"), "fromNode": parent, "toNode": nid,
                               "label": "", "created_rev": board["rev"]})
    if kind == "reply" and op.get("reply_to"):
        c = node_by_id(board, op["reply_to"])
        if c:
            board["edges"].append({"id": _new_id(board, "e"), "fromNode": c["id"], "toNode": nid,
                                   "label": "", "style": "thread", "created_rev": board["rev"]})
    return {"id": nid, "x": x, "y": y}


def op_add_comment(board_dir, board, op, author):
    text = str(op.get("text", "")).strip()
    if not text:
        raise ValueError("empty comment")
    target = node_by_id(board, op["target"]) if op.get("target") else None
    if op.get("target") and not target:
        raise ValueError(f"no node {op['target']}")
    nid = _new_id(board, "c")
    if target and op.get("x") is None:
        x = target["x"] + target.get("width", CARD_W) - 40
        y = target["y"] - 30
    else:
        x, y = int(op.get("x", 0)), int(op.get("y", 0))
    node = {"id": nid, "type": "comment", "kind": "comment", "x": x, "y": y,
            "width": COMMENT_W, "height": COMMENT_H, "text": text, "author": author,
            "target": target["id"] if target else None, "row": target.get("row") if target else None,
            "tab": _tab_of(board, {} if target else op, target),
            "resolved": False, "pinned": True, "created_rev": board["rev"], "text_rev": board["rev"],
            "created_at": now()}
    _touch(board, node)
    board["nodes"].append(node)
    return {"id": nid}


def op_update_comment(board_dir, board, op, author):
    n = node_by_id(board, op["id"])
    if not n or n["kind"] != "comment":
        raise ValueError("not a comment")
    if author == "human" and n.get("author") != "human":
        raise ValueError("can only edit your own comments")
    n["text"] = str(op["text"])
    n["resolved"] = False
    n["text_rev"] = board["rev"]
    _touch(board, n)
    return {"id": n["id"]}


UPDATABLE = {"title": str, "text": str, "risk": str, "source_url": str, "license": str,
             "attribution": str, "prompt": str, "tool": str, "src": str, "row": str,
             "x": int, "y": int, "width": int, "height": int, "status": str, "kind": str, "paths": list,
             "tags": list, "color": str}


def op_update(board_dir, board, op, author):
    n = node_by_id(board, op["id"])
    if not n:
        raise ValueError(f"no node {op['id']}")
    fields = op.get("fields", {})
    for k, v in fields.items():
        typ = UPDATABLE.get(k)
        if not typ:
            raise ValueError(f"cannot update {k!r}; allowed: {', '.join(sorted(UPDATABLE))}")
        if typ is int:
            v = int(v)
        elif typ is list:
            v = v if isinstance(v, list) else [p.strip() for p in str(v).split(",") if p.strip()]
        else:
            v = str(v)
        if k == "status":
            v = None if v in ("", "none") else v
            if v not in STATUSES:
                raise ValueError(f"bad status {v}")
        if k == "kind" and (v not in KINDS or v == "comment" or n["kind"] == "comment"):
            raise ValueError(f"bad kind {v}")
        if k == "source_url":
            v = safe_url(v)
        if k == "color":
            v = _color(v)
        if k == "row" and not row_by_id(board, v):
            raise ValueError(f"no row {v}")
        if k == "src":
            v = import_asset(board_dir, f"{n['id']}r{board['rev']}", v)
            n["type"] = "image"
        n[k] = v
    if "height" not in fields and n["kind"] != "comment":
        n["height"] = estimate_height(n["width"], bool(n.get("src")), n)
    _touch(board, n)
    return {"id": n["id"]}


def _mark_human(board, n, author, change):
    if author == "human":
        n["human_change_rev"] = board["rev"]
        n["human_change"] = change


def op_move(board_dir, board, op, author):
    n = node_by_id(board, op["id"])
    if not n:
        raise ValueError(f"no node {op['id']}")
    n["x"], n["y"] = int(op["x"]), int(op["y"])
    if op.get("width"):
        n["width"], n["height"] = int(op["width"]), int(op["height"])
    n["pinned"] = True
    _touch(board, n)
    if n["kind"] != "comment":
        _mark_human(board, n, author, "moved")
    return {"id": n["id"]}


def op_set_status(board_dir, board, op, author):
    n = node_by_id(board, op["id"])
    if not n or n["kind"] == "comment":
        raise ValueError(f"no card {op.get('id')}")
    st = op.get("status")
    if st not in STATUSES:
        raise ValueError(f"status must be one of {sorted(s for s in STATUSES if s)}")
    n["status"] = st
    _touch(board, n)
    _mark_human(board, n, author, st or "cleared")
    return {"id": n["id"], "status": st}


def op_resolve(board_dir, board, op, author):
    n = node_by_id(board, op["id"])
    if not n or n["kind"] != "comment":
        raise ValueError("not a comment")
    n["resolved"] = bool(op.get("resolved", True))
    _touch(board, n)
    return {"id": n["id"]}


def op_add_edge(board_dir, board, op, author):
    for k in ("from", "to"):
        if not node_by_id(board, op[k]):
            raise ValueError(f"no node {op[k]}")
    eid = _new_id(board, "e")
    board["edges"].append({"id": eid, "fromNode": op["from"], "toNode": op["to"],
                           "label": op.get("label", ""), "created_rev": board["rev"]})
    return {"id": eid}


def op_delete(board_dir, board, op, author):
    xid = op["id"]
    row = row_by_id(board, xid)
    if row:
        if any(n.get("row") == xid for n in board["nodes"]):
            raise ValueError(f"row {xid} still has cards; delete or move them first")
        board["rows"] = [r for r in board["rows"] if r["id"] != xid]
        return {"id": xid}
    before = len(board["nodes"]) + len(board["edges"])
    board["nodes"] = [n for n in board["nodes"] if n["id"] != xid]
    board["edges"] = [e for e in board["edges"]
                      if e["id"] != xid and e["fromNode"] != xid and e["toNode"] != xid]
    if len(board["nodes"]) + len(board["edges"]) == before:
        raise ValueError(f"no node, edge or row {xid}")
    return {"id": xid}


def op_ack(board_dir, board, op, author):
    """Ack up to the rev the agent actually read (from inbox), never past it."""
    upto = int(op.get("rev") or board["rev"])
    board["agent_seen_rev"] = max(board.get("agent_seen_rev", 0), min(upto, board["rev"]))
    return {"agent_seen_rev": board["agent_seen_rev"]}


def _apply_rich(node, spec):
    """Map-style fields shared by add_node and sync."""
    if "fields" in spec:
        node["fields"] = _fields(spec.get("fields"))
    if "tags" in spec:
        node["tags"] = _tags(spec.get("tags"))
    if "color" in spec:
        node["color"] = _color(spec.get("color"))
    if spec.get("key"):
        node["key"] = str(spec["key"])[:120]
    if "detail" in spec:  # long text shown on hover, so the card itself stays short
        node["detail"] = str(spec.get("detail") or "")[:4000]
    if node.get("kind") == "zone":
        node["status"] = None


def op_sync(board_dir, board, op, author):
    """Upsert a whole tab from a spec, matching nodes and edges by stable key. Keeps ids, so
    comments stay attached; keeps positions the human pinned by dragging."""
    t = op.get("tab") or {}
    tid = t.get("id") if isinstance(t, dict) else str(t)
    if not tid:
        raise ValueError("sync needs tab.id")
    if not tab_by_id(board, tid):
        op_add_tab(board_dir, board, {"id": tid, "title": t.get("title") if isinstance(t, dict) else tid}, author)
    elif isinstance(t, dict) and t.get("title"):
        tab_by_id(board, tid)["title"] = str(t["title"])
    existing = {n["key"]: n for n in board["nodes"] if n.get("tab") == tid and n.get("key")}
    seen, created, updated = set(), 0, 0
    for spec in op.get("nodes", []):
        key = str(spec.get("key") or "")
        if not key or key in seen:
            raise ValueError(f"every node needs a unique key (got {key!r})")
        seen.add(key)
        kind = spec.get("kind", "component")
        if kind not in KINDS - {"comment", "reply"}:
            raise ValueError(f"bad kind {kind} for {key}")
        w = int(spec.get("width") or NOTE_W)
        n = existing.get(key)
        if not n:
            n = {"id": _new_id(board, "n"), "tab": tid, "type": "text", "author": author, "pinned": False,
                 "created_rev": board["rev"], "created_at": now(), "src": None, "status": None, "row": None}
            board["nodes"].append(n)
            created += 1
        else:
            updated += 1
        n.update({"kind": kind, "title": str(spec.get("title", "")), "text": str(spec.get("text", "")),
                  "risk": str(spec.get("risk", ""))})
        if "status" in spec:
            n["status"] = spec["status"] if spec["status"] in STATUSES else None
        if spec.get("paths"):
            n["paths"] = [str(p) for p in spec["paths"]][:12]
        if spec.get("source_url"):
            n["source_url"] = safe_url(spec["source_url"])
        # a field dropped from the spec must disappear from the card, not linger from the last sync
        _apply_rich(n, {"tags": [], "detail": "", "color": None, "fields": [], **spec, "key": key})
        if not n.get("pinned"):
            n["x"], n["y"] = int(spec.get("x", 0)), int(spec.get("y", 0))
            n["width"] = w
            n["height"] = int(spec.get("height") or estimate_height(w, False, n))
        n["type"] = {"zone": "zone", "entity": "table"}.get(kind, "text")
        _touch(board, n)
    by_key = {n["key"]: n for n in board["nodes"] if n.get("tab") == tid and n.get("key")}
    old_edges, dupes = {}, set()
    for e in board["edges"]:
        if e.get("key") and e.get("tab") == tid:
            if e["key"] in old_edges:
                dupes.add(e["id"])  # heal boards written before keys were deduplicated
            else:
                old_edges[e["key"]] = e
    board["edges"] = [e for e in board["edges"] if e["id"] not in dupes]
    eseen = set()
    for spec in op.get("edges", []):
        key = str(spec.get("key") or f"{spec.get('from')}->{spec.get('to')}:{spec.get('label', '')}")
        a, b = by_key.get(spec.get("from")), by_key.get(spec.get("to"))
        if not a or not b:
            raise ValueError(f"edge {key}: unknown node key {spec.get('from') if not a else spec.get('to')}")
        style = spec.get("style", "solid")
        if style not in EDGE_STYLES:
            raise ValueError(f"edge style must be one of {sorted(EDGE_STYLES)}")
        eseen.add(key)
        e = old_edges.get(key)
        if not e:
            e = {"id": _new_id(board, "e"), "key": key, "tab": tid, "created_rev": board["rev"]}
            board["edges"].append(e)
            old_edges[key] = e  # a repeated key in the same spec updates this edge instead of adding another
        e.update({"fromNode": a["id"], "toNode": b["id"], "label": str(spec.get("label", ""))[:40],
                  "style": style, "color": _color(spec.get("color")),
                  "fromField": str(spec.get("from_field", ""))[:60], "toField": str(spec.get("to_field", ""))[:60],
                  "quiet": bool(spec.get("quiet"))})
    kept, removed = [], 0
    if op.get("prune"):
        targeted = {n.get("target") for n in board["nodes"] if n["kind"] == "comment"}
        drop = set()
        for key, n in existing.items():
            if key not in seen:
                if n["id"] in targeted:
                    kept.append(n["id"])
                    n["tags"] = _tags((n.get("tags") or []) + ["gone from source"])
                else:
                    drop.add(n["id"])
        board["nodes"] = [n for n in board["nodes"] if n["id"] not in drop]
        board["edges"] = [e for e in board["edges"] if e["fromNode"] not in drop and e["toNode"] not in drop
                          and not (e.get("tab") == tid and e.get("key") and e["key"] not in eseen)]
        removed = len(drop)
    return {"tab": tid, "created": created, "updated": updated, "removed": removed, "kept_for_comments": kept,
            "edges": len(eseen)}


OPS = {
    "add_row": op_add_row, "update_row": op_update_row, "add_node": op_add_node,
    "add_comment": op_add_comment, "update_comment": op_update_comment, "update": op_update,
    "move": op_move, "set_status": op_set_status, "resolve": op_resolve, "add_edge": op_add_edge,
    "delete": op_delete, "ack": op_ack, "sync": op_sync, "add_tab": op_add_tab, "update_tab": op_update_tab,
}


# ---------- derived state ----------

def open_comments(board):
    """A human comment is open when unresolved and no agent reply is newer than its text."""
    replies = {}
    for n in board["nodes"]:
        if n.get("reply_to") and n.get("author") == "agent":
            replies.setdefault(n["reply_to"], []).append(n)
    out = []
    for n in board["nodes"]:
        if n["kind"] != "comment" or n.get("author") != "human" or n.get("resolved"):
            continue
        text_rev = n.get("text_rev", n.get("created_rev", 0))
        if not any(r["created_rev"] > text_rev for r in replies.get(n["id"], [])):
            out.append(n)
    return out


def human_changes(board):
    """Cards the human picked, rejected or moved since the agent last acked."""
    seen = board.get("agent_seen_rev", 0)
    return [n for n in board["nodes"] if n.get("human_change_rev", 0) > seen]


def thread(board, comment):
    """The conversation a comment sits in: if it targets an agent reply, walk back to the
    original comment and its target card. Returns (root_comment, target_card, replies)."""
    chain = []
    c = comment
    seen = set()
    while c and c["id"] not in seen:
        seen.add(c["id"])
        t = node_by_id(board, c.get("target")) if c.get("target") else None
        if t and t["kind"] == "reply" and t.get("reply_to"):
            chain.append(t)
            c = node_by_id(board, t["reply_to"])
            continue
        return c, t, list(reversed(chain))
    return comment, None, list(reversed(chain))


# ---------- layout check (map tabs) ----------
# Mirrors the viewer: fit() frames the tab in a 1280x800 window minus the fixed UI
# (top bar 80px, toolbar 80px, 40px sides); zone titles sit 34px above the zone frame,
# zone subtitles take the first ~50px inside it.
FIT_W, FIT_H = 1280 - 80, 800 - 160
LIMITS = {"cards": 40, "edges": 30, "fit_zoom": 0.5, "gap": 40}  # 0.5 x 18px map titles = 9px on screen


def _rect(n):
    return (n["x"], n["y"], n["x"] + n["width"], n["y"] + n.get("height", 0))


def _hit(a, b, gap=0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def _inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]


def layout_check(board, tid, limits=None):
    """Problems that make a tab unreadable: too many cards or always-on edges, cards closer
    than the gap, cards over zone titles/subtitles, zones crossing, a fit zoom too small to read."""
    L = dict(LIMITS, **(limits or {}))
    ns = [n for n in board["nodes"] if n.get("tab") == tid and not (n["kind"] == "comment")]
    cards = [n for n in ns if n["kind"] != "zone"]
    zones = [n for n in ns if n["kind"] == "zone"]
    ids = {n["id"] for n in ns}
    loud = [e for e in board["edges"] if e.get("tab") == tid and not e.get("quiet") and e["fromNode"] in ids]
    out = []
    is_map = any(n.get("key") for n in cards)  # budgets and zoom apply to synced map tabs, not decision rows
    if is_map and len(cards) > L["cards"]:
        out.append(f"{len(cards)} cards (limit {L['cards']}): split this tab")
    if is_map and len(loud) > L["edges"]:
        out.append(f"{len(loud)} always-on edges (limit {L['edges']}): mark detail edges quiet")
    g = L["gap"]
    for i, a in enumerate(cards):
        for b in cards[i + 1:]:
            if _hit(_rect(a), _rect(b), g):
                out.append(f"too close (<{g}px): {a.get('key') or a['id']} / {b.get('key') or b['id']}")
    for z in zones:
        zr = _rect(z)
        title = (z["x"], z["y"] - 40, z["x"] + 18 + len(z.get("title", "")) * 14, z["y"])
        head = (z["x"], z["y"], z["x"] + z["width"], z["y"] + (56 if z.get("text") else 20))
        for c in cards:
            r = _rect(c)
            if _hit(r, title, 8):
                out.append(f"{c.get('key') or c['id']} covers zone title '{z['title']}'")
            elif _inside(r, zr) and _hit(r, head):
                out.append(f"{c.get('key') or c['id']} covers the subtitle of '{z['title']}'")
            elif _hit(r, zr) and not _inside(r, zr):
                out.append(f"{c.get('key') or c['id']} straddles the edge of zone '{z['title']}'")
        for z2 in zones:
            if z2 is z:
                continue
            r2 = _rect(z2)
            t2 = (z2["x"], z2["y"] - 40, z2["x"] + 18 + len(z2.get("title", "")) * 14, z2["y"])
            if _inside(r2, zr):
                continue
            if z["id"] < z2["id"] and _hit(zr, r2, g) and not _inside(zr, r2):
                out.append(f"zones too close or crossing: '{z['title']}' / '{z2['title']}'")
            if not _inside(r2, zr) and _hit(zr, t2) and not _inside(zr, r2):
                out.append(f"zone '{z['title']}' covers the title of '{z2['title']}'")
    zoom = 1.5
    if ns:
        x0 = min(n["x"] for n in ns); x1 = max(n["x"] + n["width"] for n in ns)
        y0 = min(n["y"] - 50 for n in ns); y1 = max(n["y"] + n.get("height", 0) for n in ns)
        zoom = min(1.5, FIT_W / max(1, x1 - x0), FIT_H / max(1, y1 - y0))
        if is_map and zoom < L["fit_zoom"]:
            out.append(f"fit zoom {zoom:.2f} (min {L['fit_zoom']}): text unreadable when the tab opens; split it or tighten it")
    return {"cards": len(cards), "edges": len(loud), "fit_zoom": round(zoom, 2), "problems": out}
