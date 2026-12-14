"""`hermind export`: hand over everything in the database, in a format the receiving tool can read.

One record per row of `notes` (every status, public columns, entities and outgoing links) is the full export.
For history with an unambiguous route to an active note, `canonical_id` follows that route. The database is opened the way
`hermind search` opens it and nothing is written to it. Not exported: vectors, the search index, tombstones (digests
of forgotten text) and the usage log. Copying the database file (tools/backup.py) is the way to move those too.

Standard library only; lives in the repository root so the wheel ships it.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

try:
    from . import md_export
except ImportError:  # loaded as a top-level module (hermind_cli.py from a checkout, tests, tools/)
    import md_export

FORMATS = ("json", "jsonl", "markdown")
FIRST_KEYS = ("id", "kind", "content", "keywords", "created_at")    # the five keys of the first export, kept first
PRIVATE_COLUMNS = frozenset({"project"})   # columns of `notes` that stay in the database (a path of the writer's machine)
STATUS_ORDER = ("active", "merged", "superseded", "rejected")
HISTORY_STATUSES = ("superseded", "merged")
_VERSION_LINKS = ("version_of", "superseded_by", "merged_into")


class ExportError(Exception):
    """A problem the user can fix; the message is one line."""


# -- reading the records -------------------------------------------------------------------------------------------------


def collect_records(conn, *, live_only: bool = False, scope: str | None = None) -> list[dict]:
    """Read the public note columns, entities and outgoing links, ordered by note ID and filtered by status or scope."""
    if conn.in_transaction:
        return _collect_records(conn, live_only, scope)
    # Read notes and their links from the same snapshot if another connection folds or restores a note.
    conn.execute("BEGIN")
    try:
        return _collect_records(conn, live_only, scope)
    finally:
        conn.execute("ROLLBACK")


def _collect_records(conn, live_only: bool, scope: str | None) -> list[dict]:
    sql, args = "SELECT * FROM notes", []
    where = []
    scoped = bool(scope and scope != "*")
    if live_only:
        where.append("status = 'active'")
    if scoped:
        where.append("scope = ?")
        args.append(scope)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = conn.execute(sql + " ORDER BY id", args).fetchall()
    records: list[dict] = []
    for r in rows:
        cols = list(r.keys())
        values = {k: v for k, v in zip(cols, tuple(r)) if k not in PRIVATE_COLUMNS}
        rec = {k: values[k] for k in FIRST_KEYS if k in values}
        rec.update((k, v) for k, v in values.items() if k not in rec)
        records.append(rec)
    ents: dict[int, list] = {}
    for nid, name, aliases in conn.execute(
            "SELECT ne.note_id, e.name, e.aliases FROM note_entities ne JOIN entities e ON e.id = ne.entity_id "
            "ORDER BY ne.note_id, e.name, e.id"):
        ents.setdefault(nid, []).append({"name": name, "aliases": [a for a in (aliases or "").split("|") if a]})
    links: dict[int, list] = {}
    for src, dst, rel in conn.execute("SELECT src, dst, rel FROM note_links ORDER BY src, dst, rel"):
        links.setdefault(src, []).append({"to": dst, "rel": rel})
    for rec in records:
        rec["entities"] = ents.get(rec["id"], [])
        rec["links"] = links.get(rec["id"], [])
    if any(rec["status"] in HISTORY_STATUSES for rec in records):
        # A scope filters the output rows, but their history edges can cross scopes.
        statuses = (dict(conn.execute("SELECT id, status FROM notes")) if scoped
                    else {rec["id"]: rec["status"] for rec in records})
        targets = _canonical_targets(statuses, links)
        for rec in records:
            if rec["id"] in targets:
                rec["canonical_id"] = targets[rec["id"]]
    return records


def _canonical_targets(statuses: dict[int, str], links: dict[int, list]) -> dict[int, int]:
    """Follow unambiguous history edges back from active notes, visiting each reachable note once."""
    children: dict[int, list[int]] = {}
    for note_id, status in statuses.items():
        if status in HISTORY_STATUSES:
            parents = [link for link in links.get(note_id, ()) if link["rel"] in _VERSION_LINKS]
            if len(parents) == 1:
                parent = parents[0]
                # Match the store's history route, which rejects this status/link combination.
                if status != "merged" or parent["rel"] != "superseded_by":
                    children.setdefault(parent["to"], []).append(note_id)

    # Incomplete, ambiguous and cyclic routes cannot be reached from an active note.
    pending = [(note_id, note_id) for note_id in children if statuses.get(note_id) == "active"]
    targets: dict[int, int] = {}
    while pending:
        note_id, target = pending.pop()
        for child in children.get(note_id, ()):
            targets[child] = target
            pending.append((child, target))
    return targets


def count_by_status(records: list[dict]) -> dict[str, int]:
    """Notes per status, the usual statuses first and any other status after them."""
    counts: dict[str, int] = {}
    for rec in records:
        counts[rec["status"]] = counts.get(rec["status"], 0) + 1
    order = [s for s in STATUS_ORDER if s in counts] + sorted(s for s in counts if s not in STATUS_ORDER)
    return {s: counts[s] for s in order}


def status_text(counts: dict[str, int]) -> str:
    return ", ".join(f"{s} {n}" for s, n in counts.items()) or "no notes"


# -- writing -------------------------------------------------------------------------------------------------------------


def to_json(records: list[dict]) -> str:
    return json.dumps(records, ensure_ascii=False, indent=2)


def write_private_file(path: str, text: str, *, force: bool = False) -> Path:
    """Write *text* to *path* with mode 600. An existing file is never overwritten unless *force*."""
    dest = Path(os.path.expanduser(path))
    try:
        md_export._private_write(dest, text if text.endswith("\n") else text + "\n", force=force)
    except FileExistsError:
        raise ExportError(f"{dest} already exists: choose another file name or pass --force to overwrite it") from None
    return dest


# -- entity and observation lines (--format jsonl) ----------------------------------------------------------------------


NOTE_NAME = "hermind-note-{}"


def note_name(note_id: int) -> str:
    """The stable name a note has in the entity lines: the same note always gets the same name."""
    return NOTE_NAME.format(note_id)


def _day(ts) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def markers(rec: dict, *, now: float) -> list[str]:
    """What a note says about itself, as bracketed statements, in this order and only when each one holds. Many receiving
    tools keep only the text, so the note has to say in its text that it is pending, outdated, expired or an older version."""
    out = []
    if rec["status"] == "active" and rec.get("review") == "pending":
        out.append("(waiting for review)")
    newer = sorted(l["to"] for l in rec["links"] if l["rel"] == "stale_by")
    if newer:
        out.append(f"(outdated: {note_name(newer[0])} is newer)")
    if rec.get("valid_to") is not None and rec["valid_to"] < now:
        out.append(f"(no longer valid after {_day(rec['valid_to'])})")
    if rec["status"] in HISTORY_STATUSES:
        target = rec.get("canonical_id")
        if target is None:
            target = next((l["to"] for rel in _VERSION_LINKS for l in rec["links"] if l["rel"] == rel), None)
        out.append(f"(an older version of {note_name(target)}, kept for history)" if target is not None
                   else "(an older version, kept for history)")
    return out


def _line(obj: dict) -> str:
    """One JSON object on one line. U+2028, U+2029 and U+0085 are escaped too: a reader that splits lines the way
    str.splitlines() does would otherwise cut a note in two."""
    text = json.dumps(obj, ensure_ascii=False)
    return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85", "\\u0085")


def jsonl_lines(records: list[dict], *, include_history: bool = False, now: float | None = None) -> list[str]:
    """One entity line per exported note (status active, pending ones included; with *include_history* the older
    versions too), then one relation line per link whose two ends are both exported."""
    now = time.time() if now is None else now
    keep = ("active",) + (HISTORY_STATUSES if include_history else ())
    chosen = [r for r in records if r["status"] in keep]
    lines = []
    for rec in chosen:
        text = " ".join(markers(rec, now=now) + [rec["content"]])
        lines.append(_line({"type": "entity", "name": note_name(rec["id"]), "entityType": rec["kind"],
                            "observations": [text], "hermind": rec}))
    ids = {r["id"] for r in chosen}
    for rec in chosen:
        for l in rec["links"]:
            if l["to"] in ids:
                lines.append(_line({"type": "relation", "from": note_name(rec["id"]), "to": note_name(l["to"]),
                                    "relationType": l["rel"]}))
    return lines


def run_export(store, *, fmt: str = "json", out: str | None = None, force: bool = False, live_only: bool = False,
               include_history: bool = False, by: str = "kind", scope: str | None = None, now: float | None = None) -> dict:
    """Export from an open database (a DecisionStore; only read). With *out* the text goes to that file (for markdown,
    that folder) and the result says where; without it the text is returned in result["text"] for the caller to print."""
    if fmt not in FORMATS:
        raise ExportError(f"unknown format {fmt!r}: choose one of {', '.join(FORMATS)}")
    if live_only and fmt != "json":
        raise ExportError("--live-only is for --format json (jsonl and markdown already leave out older versions "
                          "unless you add --include-history)")
    if include_history and fmt == "json":
        raise ExportError("--include-history is for --format jsonl and markdown (the JSON export always has every note)")
    if fmt == "markdown":
        if not out:
            raise ExportError("--format markdown writes a folder: give it with --out DIR")
        try:
            res = md_export.write_folder(store, out, by=by, include_history=include_history, scope=scope, force=force)
        except md_export.FolderNotEmpty as e:
            raise ExportError(str(e)) from None
        return {"ok": True, "format": fmt, "exported": res["notes"], "folders": res["folders"], "file": res["root"],
                "by_status": count_by_status([{"status": k} for k, n in res["by_status"].items() for _ in range(n)])}
    with store._lock:
        records = collect_records(store.conn, live_only=live_only, scope=scope)
    if fmt == "jsonl":
        lines = jsonl_lines(records, include_history=include_history, now=now)
        shown = [r for r in records if r["status"] in (("active",) + (HISTORY_STATUSES if include_history else ()))]
        counts = count_by_status(shown)
        result = {"ok": True, "format": fmt, "exported": len(shown), "relations": len(lines) - len(shown),
                  "by_status": counts}
        text = "\n".join(lines)
    else:
        counts = count_by_status(records)
        result = {"ok": True, "format": fmt, "exported": len(records), "by_status": counts}
        text = to_json(records)
    if out:
        result["file"] = str(write_private_file(out, text, force=force))
    else:
        result["text"] = text
    return result
