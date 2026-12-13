import sqlite3
import time
from contextlib import closing

from db_backup import backup_database
from store import DecisionStore


NOW = 1_800_000_000.0


def _database(path):
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE sample (value INTEGER)")
    return path


def test_import_rotation_uses_literal_database_name(tmp_path):
    db = _database(tmp_path / "team[1].db")
    other = _database(tmp_path / "team1.db")
    other_copy = backup_database(other, now=NOW).path
    first = backup_database(db, now=NOW).path

    latest = backup_database(db, keep=1, now=NOW)

    assert other_copy.is_file()
    assert not first.exists()
    assert latest.path.is_file()
    assert latest.path.name.endswith("-002")
    assert latest.removed == 1


def test_import_rotation_preserves_prefix_sharing_files(tmp_path):
    db = _database(tmp_path / "m.db")
    other = _database(tmp_path / "m.db.bak-import-20200101-000000-001.db")
    other_copy = backup_database(other, now=NOW).path
    first = backup_database(db, now=NOW).path
    ambiguous = first.with_name(first.name + "-wal")
    ambiguous.touch()

    latest = backup_database(db, keep=1, now=NOW)

    protected = {other, other_copy, ambiguous}
    assert protected <= set(tmp_path.iterdir())
    assert not first.exists()
    assert latest.path.is_file()
    assert latest.removed == 1


def test_reservation_ignores_prefix_sharing_database_in_the_same_second(tmp_path):
    db = _database(tmp_path / "m.db")
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(NOW))
    other = _database(tmp_path / f"m.db.bak-import-{stamp}-team-999")

    made = backup_database(db, keep=1, now=NOW)

    assert made.path.name == f"m.db.bak-import-{stamp}-001"
    assert other.is_file()
    assert made.removed == 0


def test_upgrade_rotates_across_versions_for_a_literal_database_name(tmp_path):
    db = tmp_path / "team[1].db"
    with closing(DecisionStore(str(db)).conn) as conn:
        conn.execute("PRAGMA user_version=4")

    other = _database(tmp_path / "team1.db")
    backup_database(other, prefix="bak-v2", now=NOW)
    neighbor = _database(tmp_path / f"{db.name}.bak-v4-team.db")
    backup_database(neighbor, prefix="bak-v3", now=NOW)
    oldest = tmp_path / f"{db.name}.bak-v2-20200101-000000"
    legacy = tmp_path / f"{db.name}.bak-v3-20200102-000000"
    sequenced = tmp_path / f"{db.name}.bak-v4-20200103-000000-001"
    for path in (oldest, legacy, sequenced):
        path.write_bytes(b"old copy")

    before = set(tmp_path.iterdir())
    with closing(DecisionStore(str(db)).conn):
        pass

    after = set(tmp_path.iterdir())
    assert before - after == {oldest}
    (latest,) = after - before
    assert latest.name.startswith(f"{db.name}.bak-v4-")
    with closing(sqlite3.connect(latest)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (4,)
