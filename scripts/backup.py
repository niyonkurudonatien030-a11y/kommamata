"""Back up everything AmataShield stores:   python scripts/backup.py

Writes amatashield-YYYYMMDD-HHMMSS.zip with the database, evidence, identity documents (private/), community photos
(posts/) and secret.key. The zip holds personal data: keep it private and copy it somewhere off the server.

BACKUP_DIR        where to write (default: ./backups)
BACKUP_KEEP_DAYS  delete older backup zips after this many days (default 14; 0 = keep all)
BACKUP_ENV_FILE   optional settings file to include as server.env (on your own server)
"""
import os
import sqlite3
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.config import load_config  # noqa: E402

os.umask(0o077)   # backups are readable by their owner only
cfg = load_config()
data_dir = Path(cfg["DATA_DIR"]).resolve()
database = Path(cfg["DATABASE_PATH"]).resolve()
if not database.is_file():
    sys.exit(f"No database at {database}: nothing backed up. Check DATA_DIR.")

out_dir = Path(os.getenv("BACKUP_DIR") or ROOT / "backups").resolve()
out_dir.mkdir(parents=True, exist_ok=True)
stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
target = out_dir / f"amatashield-{stamp}.zip"
part = target.with_suffix(".part")
snapshot = out_dir / f".snapshot-{stamp}.db"   # next to the output, never in /tmp

try:
    src = sqlite3.connect(database)
    dst = sqlite3.connect(snapshot)
    src.backup(dst)   # SQLite's online backup: safe while the app is running
    check = dst.execute("PRAGMA integrity_check").fetchone()[0]
    dst.close()
    src.close()
    if check != "ok":
        sys.exit(f"Database integrity check failed: {check}")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(snapshot, "amatashield.db")
        for folder in (cfg["EVIDENCE_DIR"], cfg["DOCS_DIR"], cfg["POSTS_DIR"]):
            folder = Path(folder)
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    zf.write(f, f"{folder.name}/{f.relative_to(folder).as_posix()}")
        if (data_dir / "secret.key").is_file():
            zf.write(data_dir / "secret.key", "secret.key")
        env_file = os.getenv("BACKUP_ENV_FILE")
        if env_file:
            zf.write(env_file, "server.env")
    with zipfile.ZipFile(part) as zf:
        if zf.testzip() is not None:
            sys.exit("The backup zip is damaged; nothing was replaced.")
    part.replace(target)
finally:
    for leftover in (snapshot, part):
        leftover.unlink(missing_ok=True)

keep = int(os.getenv("BACKUP_KEEP_DAYS") or "14")
if keep > 0:
    for old in out_dir.glob("amatashield-*.zip"):
        if old != target and time.time() - old.stat().st_mtime > keep * 86400:
            old.unlink()
print("Backup written:", target)
