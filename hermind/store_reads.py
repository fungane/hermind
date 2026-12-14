"""DecisionStore mixin: get/list/count/stats and entity lookups."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Iterable

try:
    from .store_common import (
        RefusedWrite, _clean_tags, _entity_key, _now, day_bounds, valid_at
    )
except ImportError:  # loaded as a top-level module (tools/)
    from store_common import (
        RefusedWrite, _clean_tags, _entity_key, _now, day_bounds, valid_at
    )


class ReadMixin:
    # -- reads --------------------------------------------------------------------------------------------------

    def get(self, note_id: int) -> dict | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
            return self._row_with_canonical(row, self._scopes(None)) if row is not None else None

    def _row_with_canonical(self, row, scopes, cache=None) -> dict:
        note = self._row(row)
        if row["status"] in ("merged", "superseded"):
            target = self._canonical_target(row, scopes, cache)
            note["canonical_id"] = target["id"] if target is not None else None
        return note

    def _history_parent(self, note_id: int):
        links = self.conn.execute(
            "SELECT dst, rel FROM note_links WHERE src=? "
            "AND rel IN ('version_of', 'merged_into', 'superseded_by') LIMIT 2", (note_id,)).fetchall()
        if len(links) > 1:
            raise RefusedWrite("cannot resolve ambiguous note history")
        return links[0] if links else None

    def _history_route(self, row, cache=None):
        """Yield each row and its outgoing history edge up to the first live or rejected row."""
        seen = set()
        while row is not None and row["id"] not in seen:
            note_id = row["id"]
            if row["status"] in ("active", "rejected"):
                yield row, None
                return
            seen.add(note_id)
            edge = self._history_parent(note_id)
            if edge is None or (row["status"] == "merged" and edge["rel"] == "superseded_by"):
                break
            yield row, edge
            row = self._fetch((edge["dst"],), cache).get(edge["dst"])
        raise RefusedWrite("cannot resolve incomplete or cyclic note history")

    def _canonical_target(self, row, scopes, cache=None):
        try:
            for member, edge in self._history_route(row, cache):
                if scopes is not None and member["scope"] not in scopes:
                    return None
                if edge is None and member["status"] == "active":
                    return member
        except RefusedWrite:
            return None
        return None

    def _drop_deleted_notes(self, notes: list[dict]) -> list[dict]:
        with self._lock:
            present = self._fetch(n["id"] for n in notes)
        return [n for n in notes if n["id"] in present]

    def list(self, kind: str | None = None, limit: int = 20, now: float | None = None,
             include_expired: bool = False, include_hidden: bool = False, scope: str | None = None,
             tags: str | Iterable[str] = "") -> list[dict]:
        now = _now() if now is None else now
        sql, args = "SELECT * FROM notes WHERE 1=1", []
        sc = self._scopes(scope)
        if sc is not None:
            sql += f" AND scope IN ({','.join('?' * len(sc))})"
            args += sc
        for t in _clean_tags(tags).split():
            sql += " AND (' ' || tags || ' ') LIKE ?"
            args.append(f"% {t} %")
        if kind:
            sql += " AND kind=?"
            args.append(kind)
        if not include_expired:
            sql += " AND (expires_at IS NULL OR expires_at > ? OR pinned=1)"
            args.append(now)
        if not include_hidden:
            sql += " AND status='active'"
        sql += " ORDER BY pinned DESC, created_at DESC LIMIT ?"
        args.append(max(1, min(int(limit or 20), 500)))
        with self._lock:
            cache = {}
            return [self._row_with_canonical(r, sc, cache) for r in self.conn.execute(sql, args)]

    def count(self) -> int:
        with self._lock:
            return self.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]

    def stats(self) -> dict:
        with self._lock:
            kinds = dict(self.conn.execute("SELECT kind, COUNT(*) FROM notes WHERE status='active' GROUP BY kind"))
            status = dict(self.conn.execute("SELECT status, COUNT(*) FROM notes GROUP BY status"))
            ents = self.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
            links = self.conn.execute("SELECT COUNT(*) FROM entity_links").fetchone()[0]
        return {"notes": sum(status.values()), "by_status": status, "active_by_kind": kinds, "entities": ents,
                "entity_links": links}

    def known_projects(self) -> list[str]:
        """The distinct project values stored on notes (internal; see project.py), oldest first. Reads the partial index only."""
        with self._lock:
            return [r[0] for r in self.conn.execute(
                "SELECT project FROM notes WHERE project IS NOT NULL GROUP BY project ORDER BY MIN(id)")]

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        d = {k: r[k] for k in ("id", "content", "kind", "keywords", "created_at", "expires_at", "source_session",
                               "pinned")}
        keys = r.keys()   # an allow-list: the internal `project` column is never copied into a note
        for k in ("status", "canonical_id", "proof_count", "event_at", "trust", "valid_to", "candidate", "scope", "tags",
                  "access_count", "last_access", "gen_keywords", "gen_at", "gen_model", "learned_terms", "review", "valid_from",
                  "shown_count", "opened_count", "fb_at", "locked"):
            if k in keys:
                d[k] = r[k]
        return d

    def note_entities(self, note_ids: Iterable[int]) -> dict[int, list[tuple[int, str, int]]]:
        ids = list(note_ids)
        out: dict[int, list] = defaultdict(list)
        if not ids:
            return out
        q = ",".join("?" * len(ids))
        for r in self.conn.execute(f"SELECT ne.note_id, e.id, e.name, e.df FROM note_entities ne JOIN entities e "
                                   f"ON e.id=ne.entity_id WHERE ne.note_id IN ({q})", ids):
            out[r[0]].append((r[1], r[2], r[3]))
        return out

    def _historical_ids(self, rows: Iterable[sqlite3.Row], day_end: float) -> set[int]:
        """Intersect stored validity windows with the wording in force at the end of the day."""
        valid = {r["id"] for r in rows if valid_at(r, day_end)}
        ids = list(valid)
        if not ids:
            return valid
        # Imports recreate links at import time and carry the original validity end on the snapshot.
        imported = self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='import_batch_notes'").fetchone()
        import_join = "LEFT JOIN import_batch_notes b ON b.note_id=h.id" if imported else ""
        edit_time = "CASE WHEN b.note_id IS NULL THEN l.created_at ELSE h.valid_to END" if imported else "l.created_at"
        for i in range(0, len(ids), 400):
            chunk = ids[i:i + 400]
            q = ",".join("?" * len(chunk))
            edits = self.conn.execute(f"""
                WITH families(id) AS (
                    SELECT id FROM notes WHERE id IN ({q})
                    UNION
                    SELECT dst FROM note_links WHERE src IN ({q}) AND rel='version_of'
                )
                SELECT DISTINCT l.src, l.dst, {edit_time} AS edited_at,
                       n.status='superseded' AND n.valid_to < ? AS closed
                FROM families f JOIN note_links l ON l.dst=f.id JOIN notes h ON h.id=l.src JOIN notes n ON n.id=l.dst
                {import_join}
                WHERE l.rel='version_of' AND h.status!='merged' AND h.scope=n.scope AND h.valid_to IS NOT NULL
                ORDER BY l.dst, edited_at, l.src
            """, (*chunk, *chunk, day_end))
            # The first edit after the requested day retired the wording in force on that day.
            selected = set()
            for src, dst, edited_at, closed in edits:
                if closed or edited_at < day_end or dst in selected:
                    valid.discard(src)
                else:
                    selected.add(dst)
                    valid.discard(dst)
        return valid

    def related(self, entity: str, limit: int = 20, now: float | None = None, timeline: bool = False,
                as_of=None) -> dict:
        """Notes about an entity (name or alias) plus its most co-mentioned entities. timeline=True lists them oldest
        first and keeps superseded versions (merged duplicates stay hidden), each marked current / outdated.
        as_of ('YYYY-MM-DD'): only notes valid on that day (see search); superseded versions are kept."""
        now = _now() if now is None else now
        as_end = day_bounds(as_of)[1] if as_of not in (None, "") else None
        timeline = timeline or as_end is not None
        limit = int(limit)
        with self._lock:
            ids = self.detect_entities(entity)
            key = _entity_key(entity)
            row = self.conn.execute("SELECT id FROM entities WHERE key=?", (key,)).fetchone()
            if row:
                ids = {row["id"]: 1.0, **ids}
            if not ids:
                return {"entity": entity, "found": False, "notes": [], "related_entities": []}
            eid = next(iter(ids))
            ent = self.conn.execute("SELECT * FROM entities WHERE id=?", (eid,)).fetchone()
            statuses = "('active','superseded')" if timeline else "('active')"
            sql = ("SELECT n.* FROM note_entities ne JOIN notes n ON n.id=ne.note_id WHERE ne.entity_id=? AND "
                   f"n.status IN {statuses} AND (n.expires_at IS NULL OR n.expires_at > ? OR n.pinned=1 "
                   "OR n.status='superseded') ORDER BY COALESCE(n.event_at, n.created_at) DESC, n.id DESC")
            rows = self.conn.execute(sql + " LIMIT ?", (eid, now, limit if as_end is None else -1)).fetchall()
            if as_end is not None:
                valid = self._historical_ids(rows, as_end)
                rows = [r for r in rows if r["id"] in valid]
                if limit >= 0:
                    rows = rows[:limit]
            if timeline:  # keep the newest matches, shown oldest first
                rows.reverse()
            cache = {r["id"]: r for r in rows}
            notes = [self._row_with_canonical(r, self._scopes(None), cache) for r in rows]
            if timeline:
                stale = self.stale_ids([n["id"] for n in notes])
                for n in notes:
                    if n["id"] in stale:
                        n["outdated_by"] = stale[n["id"]]
            rel = [{"name": r[0], "weight": r[1]} for r in self.conn.execute(
                "SELECT e.name, l.weight FROM entity_links l JOIN entities e ON e.id = CASE WHEN l.a=? THEN l.b "
                "ELSE l.a END WHERE l.a=? OR l.b=? ORDER BY l.weight DESC LIMIT 10", (eid, eid, eid))]
        return {"entity": ent["name"], "found": True, "aliases": [a for a in ent["aliases"].split("|") if a],
                "mentions": ent["df"], "notes": notes, "related_entities": rel}
