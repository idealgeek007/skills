#!/usr/bin/env python3
"""Agent CLI for the visual board. Run with --help on any subcommand.
Board dir: --board PATH, else the nearest .board/ walking up from the cwd."""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import boardlib as bl  # noqa: E402


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def board_dir(args, must=True):
    d = args.board or bl.find_board()
    if must and (not d or not os.path.isfile(os.path.join(d, bl.BOARD_FILE))):
        die("no board found; run `board.py init` in the project root or pass --board")
    return d


def _unescape(v):
    return v.replace("\\n", "\n") if isinstance(v, str) else v


def op(args, payload):
    payload = {k: ({fk: _unescape(fv) for fk, fv in v.items()} if isinstance(v, dict) else _unescape(v))
               for k, v in payload.items()}
    try:
        return bl.apply_op(board_dir(args), payload, "agent")
    except (ValueError, KeyError, TypeError) as e:
        die(str(e))
    except OSError as e:  # includes URLError from image downloads
        die(f"{type(e).__name__}: {e}")


def short(n, width=70):
    t = (n.get("title") or n.get("text") or "").replace("\n", " ")
    return t if len(t) <= width else t[: width - 1] + "…"


def fmt_node(n):
    st = n.get("status") or ""
    mark = {"picked": "✓", "rejected": "✗", "done": "■", "proposed": "·"}.get(st, " ")
    img = " [img]" if n.get("src") else ""
    return f"{mark} {n['id']:<5} {n['kind']:<9} {n.get('author','')[:1]}{img}  {short(n)}"


# ---------- commands ----------

def cmd_init(args):
    d = args.board or os.path.join(os.getcwd(), ".board")
    created = bl.init_board(d, args.title)
    print(("created " if created else "exists  ") + d)


def _alive(d):
    try:
        with open(os.path.join(d, "server.json")) as f:
            info = json.load(f)
        os.kill(info["pid"], 0)
        with socket.create_connection(("127.0.0.1", info["port"]), timeout=1):
            return info
    except (OSError, ValueError, KeyError):
        return None


def cmd_serve(args):
    d = board_dir(args)
    info = _alive(d)
    if info:
        print(f"running  http://127.0.0.1:{info['port']}/")
        return
    log = open(os.path.join(d, "server.log"), "a")
    cmd = [sys.executable, "-I", os.path.join(HERE, "serve.py"), d]
    if args.port:
        cmd += ["--port", str(args.port)]
    subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(50):
        time.sleep(0.1)
        info = _alive(d)
        if info:
            print(f"started  http://127.0.0.1:{info['port']}/")
            return
    die(f"server did not start; see {os.path.join(d, 'server.log')}")


def cmd_stop(args):
    d = board_dir(args)
    info = _alive(d)
    if not info:
        print("not running")
        return
    os.kill(info["pid"], signal.SIGTERM)
    print("stopped")


def cmd_snap(args):
    """Headless-browser screenshot of the whole board (auto-fit) so the agent can see the layout."""
    import shutil
    import tempfile
    d = board_dir(args)
    info = _alive(d)
    if not info:
        die("viewer not running; run `board.py serve` first")
    exe = next((shutil.which(b) for b in ("chromium", "google-chrome-stable", "google-chrome",
                                          "chromium-browser", "brave") if shutil.which(b)), None)
    if not exe:
        die("no chromium/chrome found; screenshot the URL with any browser tool instead")
    out = os.path.abspath(args.out or os.path.join(d, "snap.png"))
    w, h = args.size.split("x")
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={prof}", f"--window-size={w},{h}",
                        "--virtual-time-budget=4000", f"--screenshot={out}",
                        f"http://127.0.0.1:{info['port']}/" + (f"?tab={args.tab}" if args.tab else "")],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if not os.path.isfile(out):
        die("screenshot failed")
    print(out)


def cmd_row(args):
    r = op(args, {"op": "add_row", "title": args.title, "axis": args.axis or "", "tab": args.tab})
    print(r["id"])


def _node_payload(args, kind=None):
    p = {"op": "add_node", "kind": kind or args.kind}
    for k in ("tab", "row", "under", "right_of", "title", "text", "risk", "src", "source_url", "license",
              "attribution", "prompt", "tool", "status", "x", "y", "width", "height"):
        v = getattr(args, k, None)
        if v is not None:
            p[k] = v
    if getattr(args, "paths", None):
        p["paths"] = args.paths
    if getattr(args, "from_", None):
        p["from"] = args.from_
    return p


def cmd_add(args):
    if args.kind == "reference" and args.src and not args.license:
        die("references need --license (copy it from the source page, or write 'unverified')")
    r = op(args, _node_payload(args))
    print(f"{r['id']}  at ({r['x']},{r['y']})")


def cmd_reply(args):
    b = bl.load(board_dir(args))
    c = bl.node_by_id(b, args.to)
    if not c or c["kind"] != "comment":
        die(f"{args.to} is not a comment")
    p = {"op": "add_node", "kind": "reply", "text": args.text, "reply_to": args.to}
    if c.get("row"):
        p["row"] = c["row"]  # end of the comment's row: visible, never on top of cards
    else:
        p["right_of"] = args.to
    r = op(args, p)
    if args.resolve:
        op(args, {"op": "resolve", "id": args.to})
    print(r["id"])


def cmd_done(args):
    p = {"op": "add_node", "kind": "done", "title": "Done", "text": args.text, "status": "done"}
    if args.paths:
        p["paths"] = args.paths
    if args.from_:
        p["from"] = args.from_
        p["under"] = args.from_[0]
    r = op(args, p)
    for cid in args.resolves or []:
        op(args, {"op": "resolve", "id": cid})
    print(r["id"])


def cmd_edge(args):
    print(op(args, {"op": "add_edge", "from": args.src, "to": args.dst, "label": args.label or ""})["id"])


def cmd_status(args):
    st = None if args.status == "none" else args.status
    for nid in args.ids:
        op(args, {"op": "set_status", "id": nid, "status": st})
    print("ok")


def cmd_update(args):
    fields = {}
    for kv in args.set:
        if "=" not in kv:
            die(f"--set wants key=value, got {kv}")
        k, v = kv.split("=", 1)
        fields[k] = v
    op(args, {"op": "update", "id": args.id, "fields": fields})
    print("ok")


def cmd_move(args):
    op(args, {"op": "move", "id": args.id, "x": args.x, "y": args.y})
    print("ok")


def cmd_resolve(args):
    for cid in args.ids:
        op(args, {"op": "resolve", "id": cid})
    print("ok")


def cmd_delete(args):
    for nid in args.ids:
        op(args, {"op": "delete", "id": nid})
    print("ok")


def cmd_inbox(args):
    d = board_dir(args)
    b = bl.load(d)
    comments = bl.open_comments(b)
    changes = bl.human_changes(b)
    rev = b["rev"]
    print(f"board rev {rev}  (agent last acked rev {b.get('agent_seen_rev', 0)})")
    if not comments and not changes:
        print("inbox empty")
        return
    if comments:
        print(f"\nOPEN COMMENTS ({len(comments)})")
        for c in comments:
            root, target, replies = bl.thread(b, c)
            tab = bl.tab_by_id(b, c.get("tab")) or {}
            print(f"\n- {c['id']} [tab {tab.get('title', '?')}]: “{c['text']}”")
            if replies:
                print(f"  (answering your earlier reply; thread started at {root['id']})")
                print(f"  {root['id']} human: “{root['text']}”")
                for r in replies:
                    print(f"  {r['id']} agent: “{r['text']}”")
            if target:
                print(f"  on {target['id']} ({target['kind']}, {target.get('status') or '-'}): {short(target, 80)}"
                      + (f"  key={target['key']}" if target.get("key") else ""))
                if target.get("src"):
                    print(f"  image: {os.path.join(d, target['src'])}")
            elif not replies:
                print("  on empty canvas")
    if changes:
        print(f"\nHUMAN CHANGES since rev {b.get('agent_seen_rev', 0)}")
        for n in changes:
            print(f"- {n['id']} {n.get('human_change')}: {n['kind']} {short(n, 60)}")
    print(f"\nwhen every item is handled: board.py ack --rev {rev}")
    if args.ack:
        op(args, {"op": "ack", "rev": rev})
        print("acked")


def cmd_ack(args):
    print("acked up to rev", op(args, {"op": "ack", "rev": args.rev})["agent_seen_rev"])


def cmd_rowset(args):
    op(args, {"op": "update_row", "id": args.id, "title": args.title, "axis": args.axis})
    print("ok")


def cmd_show(args):
    b = bl.load(board_dir(args))
    print(f"{b['title']}  rev {b['rev']}  {len(b['nodes'])} nodes  {len(b['edges'])} edges")
    tabs = [t for t in b["tabs"] if not args.tab or t["id"] == args.tab]
    if args.tab and not tabs:
        die(f"no tab {args.tab}")
    ids = {n["id"]: n for n in b["nodes"]}
    for t in tabs:
        nodes = [n for n in b["nodes"] if n.get("tab") == t["id"] and (args.all or n["kind"] != "comment")]
        rows = [r for r in b["rows"] if r.get("tab") == t["id"]]
        print(f"\n=== tab {t['id']}: {t['title']} ({len(nodes)} cards)")
        keyed = [n for n in nodes if n.get("key")]
        if keyed and not args.all:
            kinds = {}
            for n in keyed:
                kinds[n["kind"]] = kinds.get(n["kind"], 0) + 1
            print("  synced map: " + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())) +
                  "  (`show --tab ID --all` lists every card)")
            nodes = [n for n in nodes if not n.get("key")]
        by_row = {}
        for n in nodes:
            by_row.setdefault(n.get("row"), []).append(n)
        for r in rows:
            if args.row and r["id"] != args.row:
                continue
            print(f"\n[{r['id']}] {r['title']}" + (f"  — axis: {r['axis']}" if r.get("axis") else ""))
            for n in by_row.get(r["id"], []):
                print("  " + fmt_node(n))
        if not args.row and by_row.get(None):
            print("\n[no row]")
            for n in by_row[None]:
                print("  " + fmt_node(n) + (f"  key={n['key']}" if n.get("key") else ""))
        edges = [f"{e['fromNode']}→{e['toNode']}" for e in b["edges"] if e.get("style") != "thread"
                 and not e.get("key") and ids.get(e["fromNode"], {}).get("tab") == t["id"]]
        if edges and not args.row:
            print("\nedges: " + " ".join(edges))


def cmd_tab(args):
    if args.rename:
        op(args, {"op": "update_tab", "id": args.rename, "title": args.title})
        print("ok")
        return
    if args.title:
        print(op(args, {"op": "add_tab", "title": args.title, "id": args.id})["id"])
        return
    for t in bl.load(board_dir(args))["tabs"]:
        print(f"{t['id']:<10} {t['title']}")


def cmd_sync(args):
    with open(args.spec) as f:
        spec = json.load(f)
    spec["op"] = "sync"
    if args.prune:
        spec["prune"] = True
    r = op(args, spec)
    print(f"tab {r['tab']}: {r['created']} created, {r['updated']} updated, {r['removed']} removed, "
          f"{r['edges']} edges" + (f"; kept for comments: {' '.join(r['kept_for_comments'])}" if r["kept_for_comments"] else ""))


def cmd_check(args):
    b = bl.load(board_dir(args))
    tabs = [t["id"] for t in b["tabs"]] if args.all else [args.tab or b["tabs"][0]["id"]]
    bad = 0
    for tid in tabs:
        if not bl.tab_by_id(b, tid):
            die(f"no tab {tid}")
        r = bl.layout_check(b, tid)
        print(f"{tid}: {r['cards']} cards, {r['edges']} always-on edges, fit zoom {r['fit_zoom']}"
              + ("  OK" if not r["problems"] else f"  {len(r['problems'])} problem(s)"))
        for p in r["problems"][:25]:
            print("  - " + p)
        if len(r["problems"]) > 25:
            print(f"  … {len(r['problems']) - 25} more")
        bad += len(r["problems"])
    sys.exit(1 if bad else 0)


def cmd_get(args):
    b = bl.load(board_dir(args))
    n = bl.node_by_id(b, args.id)
    if not n:
        die(f"no node {args.id}")
    out = dict(n)
    if n.get("src"):
        out["src_abs"] = os.path.join(board_dir(args), n["src"])
    print(json.dumps(out, indent=1, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(prog="board.py", description=__doc__)
    p.add_argument("--board", help="path to the .board directory")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create .board/ in the cwd (or --board)")
    s.add_argument("--title", default=os.path.basename(os.getcwd()))
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("serve", help="start the browser viewer (idempotent); prints the URL")
    s.add_argument("--port", type=int)
    s.set_defaults(fn=cmd_serve)
    sub.add_parser("stop", help="stop the viewer server").set_defaults(fn=cmd_stop)

    s = sub.add_parser("snap", help="screenshot the whole board to .board/snap.png (needs serve)")
    s.add_argument("--out")
    s.add_argument("--size", default="1600x1000")
    s.add_argument("--tab", help="tab id to screenshot (default: first tab)")
    s.set_defaults(fn=cmd_snap)

    s = sub.add_parser("tab", help="list tabs; --title T adds one; --rename ID --title T renames")
    s.add_argument("--title")
    s.add_argument("--id", help="id for a new tab (default t<N>)")
    s.add_argument("--rename", metavar="ID")
    s.set_defaults(fn=cmd_tab)

    s = sub.add_parser("sync", help="upsert a whole tab from a JSON spec, matched by stable keys (see references/map.md)")
    s.add_argument("spec")
    s.add_argument("--prune", action="store_true", help="remove keyed cards/edges missing from the spec (cards with comments are kept)")
    s.set_defaults(fn=cmd_sync)

    s = sub.add_parser("check", help="layout check: card/edge budget, spacing, zone titles, fit zoom (exit 1 on problems)")
    s.add_argument("--tab")
    s.add_argument("--all", action="store_true")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("row", help="add a row (one stage / one axis of variation); prints row id")
    s.add_argument("title")
    s.add_argument("--tab", help="tab id (default: first tab)")
    s.add_argument("--axis", help="the single thing the takes in this row differ on")
    s.set_defaults(fn=cmd_row)

    s = sub.add_parser("add", help="add a card (image and/or text); prints node id")
    s.add_argument("--kind", default="concept", choices=sorted(bl.KINDS - {"comment"}))
    s.add_argument("--tab", help="tab id (default: the row's or anchor's tab, else the first)")
    s.add_argument("--row")
    s.add_argument("--under", help="place below this node")
    s.add_argument("--right-of", dest="right_of", help="place right of this node")
    s.add_argument("--from", dest="from_", nargs="+", help="draw edges from these parent nodes")
    s.add_argument("--title")
    s.add_argument("--text")
    s.add_argument("--risk", help="what is wrong or uncertain about THIS take as drawn")
    s.add_argument("--src", help="local image path or http(s) URL; copied into assets/")
    s.add_argument("--source-url", dest="source_url")
    s.add_argument("--license")
    s.add_argument("--attribution")
    s.add_argument("--prompt", help="generation prompt used for this image")
    s.add_argument("--tool", help="tool/model that made the image")
    s.add_argument("--status", choices=["proposed", "picked", "rejected", "done"])
    s.add_argument("--paths", nargs="+", help="project files this card corresponds to")
    s.add_argument("--x", type=int)
    s.add_argument("--y", type=int)
    s.add_argument("--width", type=int)
    s.add_argument("--height", type=int)
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("reply", help="answer a human comment (placed beside it)")
    s.add_argument("--to", required=True)
    s.add_argument("--text", required=True)
    s.add_argument("--resolve", action="store_true", help="also mark the comment resolved")
    s.set_defaults(fn=cmd_reply)

    s = sub.add_parser("done", help="post a Done card: what shipped into the project, what is out")
    s.add_argument("--text", required=True)
    s.add_argument("--from", dest="from_", nargs="+", help="nodes this Done card closes out")
    s.add_argument("--paths", nargs="+")
    s.add_argument("--resolves", nargs="+", help="comment ids to resolve")
    s.set_defaults(fn=cmd_done)

    s = sub.add_parser("edge", help="connect two nodes")
    s.add_argument("src")
    s.add_argument("dst")
    s.add_argument("--label")
    s.set_defaults(fn=cmd_edge)

    s = sub.add_parser("status", help="set status on nodes")
    s.add_argument("status", choices=["proposed", "picked", "rejected", "done", "none"])
    s.add_argument("ids", nargs="+")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("update", help="patch fields: update n3 --set text='...' risk='...' src=path paths=a.png,b.png")
    s.add_argument("id")
    s.add_argument("--set", nargs="+", required=True)
    s.set_defaults(fn=cmd_update)

    s = sub.add_parser("move", help="move a node")
    s.add_argument("id")
    s.add_argument("x", type=int)
    s.add_argument("y", type=int)
    s.set_defaults(fn=cmd_move)

    s = sub.add_parser("resolve", help="mark comments resolved")
    s.add_argument("ids", nargs="+")
    s.set_defaults(fn=cmd_resolve)

    s = sub.add_parser("delete", help="delete nodes, edges or empty rows (prefer status rejected: keep the record)")
    s.add_argument("ids", nargs="+")
    s.set_defaults(fn=cmd_delete)

    s = sub.add_parser("inbox", help="open human comments + human status/move changes")
    s.add_argument("--ack", action="store_true", help="ack up to the printed rev (only if you will handle everything now)")
    s.set_defaults(fn=cmd_inbox)
    s = sub.add_parser("ack", help="mark human changes seen up to --rev (the rev inbox printed)")
    s.add_argument("--rev", type=int, required=True)
    s.set_defaults(fn=cmd_ack)

    s = sub.add_parser("rowset", help="rename a row or change its axis")
    s.add_argument("id")
    s.add_argument("--title")
    s.add_argument("--axis")
    s.set_defaults(fn=cmd_rowset)

    s = sub.add_parser("show", help="compact outline of tabs, rows and nodes")
    s.add_argument("--tab")
    s.add_argument("--row")
    s.add_argument("--all", action="store_true", help="include comments")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("get", help="full JSON of one node")
    s.add_argument("id")
    s.set_defaults(fn=cmd_get)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
