import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv
from notion_client import Client

load_dotenv()
notion = Client(auth=os.environ["NOTION_TOKEN"])
DB_ID = os.environ["NOTION_DATABASE_ID"]
DS_ID = os.environ.get("NOTION_DATA_SOURCE_ID", "42966c78-3fdb-81df-9c89-000b1845390b")

args = [a for a in sys.argv[1:] if not a.startswith("--")]
DRY = "--dry-run" in sys.argv
DEFAULT_DB = "~/Documents/kobo-backup/2026-11-30/KoboReader.sqlite"
db_path = Path(os.path.expanduser(args[0] if args else DEFAULT_DB))


def clip(s):
    return (s or "").strip()[:2000]


def libro_name(volume_id, title):
    if title:
        return title.strip()[:2000]
    return os.path.splitext(os.path.basename(volume_id))[0][:2000]


def plain(rich_text):
    return "".join(t.get("plain_text", "") for t in rich_text)


con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
rows = con.execute("""
    SELECT b.Text, b.Annotation, b.DateCreated, b.VolumeID, c.Title
    FROM Bookmark b
    LEFT JOIN content c ON c.ContentID = b.VolumeID
    WHERE b.Type = 'highlight' AND b.Text IS NOT NULL AND TRIM(b.Text) != ''
    GROUP BY b.BookmarkID
    ORDER BY b.DateCreated
""").fetchall()

existing = set()
cursor = None
while True:
    kwargs = {"data_source_id": DS_ID, "page_size": 100}
    if cursor:
        kwargs["start_cursor"] = cursor
    resp = notion.data_sources.query(**kwargs)
    for page in resp["results"]:
        p = page["properties"]
        existing.add((plain(p["Libro"]["rich_text"]).strip(), plain(p["Highlight"]["title"]).strip()))
    if not resp.get("has_more"):
        break
    cursor = resp["next_cursor"]

new = skipped = 0
for text, note, created, volume_id, title in rows:
    libro, hl = libro_name(volume_id, title), clip(text)
    if (libro, hl) in existing:
        skipped += 1
        continue
    props = {
        "Highlight": {"title": [{"text": {"content": hl}}]},
        "Libro": {"rich_text": [{"text": {"content": libro}}]},
    }
    if note and note.strip():
        props["Nota"] = {"rich_text": [{"text": {"content": clip(note)}}]}
    if created:
        props["Fecha"] = {"date": {"start": created[:10]}}
    if DRY:
        print("NUEVO:", libro, "|", hl[:60])
    else:
        notion.pages.create(parent={"database_id": DB_ID}, properties=props)
    new += 1

print(f"{'(dry-run) ' if DRY else ''}nuevos: {new} | ya estaban: {skipped}")
