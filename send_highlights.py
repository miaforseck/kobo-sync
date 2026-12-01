import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv
from notion_client import Client

from pagina import ubicacion

load_dotenv()
notion = Client(auth=os.environ["NOTION_TOKEN"])
DB_ID = os.environ["NOTION_DATABASE_ID"]
DS_ID = os.environ.get("NOTION_DATA_SOURCE_ID", "42966c78-3fdb-81df-9c89-000b1845390b")

args = [a for a in sys.argv[1:] if not a.startswith("--")]
DRY = "--dry-run" in sys.argv
DEFAULT_DB = "~/Documents/kobo-backup/2026-11-30/KoboReader.sqlite"
BOOKS_DIR = os.path.expanduser("~/Documents/kobo-backup/2026-11-30/books/")
db_path = Path(os.path.expanduser(args[0] if args else DEFAULT_DB))


def clip(s):
    return (s or "").strip()[:2000]


def libro_name(volume_id, title):
    if title:
        return title.strip()[:2000]
    return os.path.splitext(os.path.basename(volume_id))[0][:2000]


def plain(rich_text):
    return "".join(t.get("plain_text", "") for t in rich_text)


def rt(s):
    return {"rich_text": [{"text": {"content": s[:2000]}}] if s else []}


def to_prop(name, value):
    if name in ("Capítulo #", "% del libro"):
        return {"number": value}
    return rt(str(value))


def vacia(page_props, name):
    p = page_props.get(name)
    if p is None:
        return True
    if p["type"] == "number":
        return p["number"] is None
    return plain(p["rich_text"]).strip() == ""


con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
rows = con.execute("""
    SELECT b.Text, b.Annotation, b.DateCreated, b.VolumeID, c.Title,
           b.StartContainerPath, b.ChapterProgress, b.BookmarkID
    FROM Bookmark b
    LEFT JOIN content c ON c.ContentID = b.VolumeID
    WHERE b.Type = 'highlight' AND b.Text IS NOT NULL AND TRIM(b.Text) != ''
    GROUP BY b.BookmarkID
    ORDER BY b.DateCreated
""").fetchall()

existing = {}
cursor = None
while True:
    kwargs = {"data_source_id": DS_ID, "page_size": 100}
    if cursor:
        kwargs["start_cursor"] = cursor
    resp = notion.data_sources.query(**kwargs)
    for page in resp["results"]:
        p = page["properties"]
        key = (plain(p["Libro"]["rich_text"]).strip(), plain(p["Highlight"]["title"]).strip())
        existing[key] = page
    if not resp.get("has_more"):
        break
    cursor = resp["next_cursor"]

new = skipped = updated = 0
for text, note, created, volume_id, title, start_path, prog, bid in rows:
    libro, hl = libro_name(volume_id, title), clip(text)
    extras = ubicacion(BOOKS_DIR, volume_id, start_path, prog)
    extras["ID Kobo"] = bid
    key = (libro, hl)
    if key in existing:
        page = existing[key]
        falta = {k: v for k, v in extras.items() if vacia(page["properties"], k)}
        if falta:
            if DRY:
                print("RELLENAR:", libro[:25], "|", hl[:40], "|", falta)
            else:
                notion.pages.update(page_id=page["id"],
                                    properties={k: to_prop(k, v) for k, v in falta.items()})
            updated += 1
        skipped += 1
        continue
    props = {
        "Highlight": {"title": [{"text": {"content": hl}}]},
        "Libro": {"rich_text": [{"text": {"content": libro}}]},
    }
    for k, v in extras.items():
        props[k] = to_prop(k, v)
    if note and note.strip():
        props["Nota"] = {"rich_text": [{"text": {"content": clip(note)}}]}
    if created:
        props["Fecha"] = {"date": {"start": created[:10]}}
    if DRY:
        print("NUEVO:", libro, "|", hl[:60], "|", extras)
    else:
        notion.pages.create(parent={"database_id": DB_ID}, properties=props)
    new += 1

print(f"{'(dry-run) ' if DRY else ''}nuevos: {new} | ya estaban: {skipped} | rellenados: {updated}")
