"""Manda las notas a mano (markups) del Kobo a Notion, con imagen, capitulo, %, fecha."""
import argparse, glob, json, os, re, sqlite3, zipfile
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from notion_client import Client
from pagina import pagina_de

load_dotenv()
BASE = os.path.expanduser("~/Documents/kobo-backup/2026-11-30/")
DS_ID = os.getenv("NOTION_DATA_SOURCE_ID", "42966c78-3fdb-81df-9c89-000b1845390b")
TZ = ZoneInfo("America/Mexico_City")


def rt(s):
    return {"rich_text": [{"text": {"content": s[:2000]}}] if s else []}


def load_toc():
    z = zipfile.ZipFile(glob.glob(BASE + "books/*.epub")[0])
    navname = next(n for n in z.namelist() if n.endswith("nav_r1.xhtml") or "_nav" in n)
    nav = z.read(navname).decode("utf8", "ignore")
    toc = re.search(r'<nav[^>]*epub:type="toc".*?</nav>', nav, re.S).group(0)
    out = {}
    for href, txt in re.findall(r'<a[^>]*href="([^"#]+)[^"]*"[^>]*>(.*?)</a>', toc, re.S):
        out[href.split("/")[-1]] = re.sub(r"<[^>]+>", "", txt).strip()
    return out


def book_title(db, contentid):
    row = db.execute("select Title from content where ContentID=?", (contentid.split("#")[0],)).fetchone()
    if row and row[0]:
        return row[0]
    stem = os.path.basename(contentid.split("#")[0])
    return stem.rsplit(".", 1)[0].split(" - ")[0]


def upload_png(notion, path):
    name = os.path.basename(path)
    up = notion.file_uploads.create(mode="single_part", filename=name, content_type="image/png")
    with open(path, "rb") as f:
        try:
            notion.file_uploads.send(file_upload_id=up["id"], file=(name, f, "image/png"))
        except Exception:
            f.seek(0)
            notion.file_uploads.send(file_upload_id=up["id"], file=f)
    return up["id"], name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--db", default=BASE + "KoboReader.sqlite")
    args = ap.parse_args()

    notion = Client(auth=os.environ["NOTION_TOKEN"])
    notes = json.load(open(BASE + "markup_notes.json"))
    toc = load_toc()
    epub = glob.glob(BASE + "books/*.epub")[0]
    db = sqlite3.connect(args.db)
    rows = db.execute(
        "select BookmarkID, ContentID, StartContainerPath, ChapterProgress, DateCreated "
        "from Bookmark where Type='markup' order by DateCreated").fetchall()

    nuevas = 0
    for bid, cid, path, prog, created in rows:
        data = next((v for k, v in notes.items() if bid.startswith(k)), None)
        if data is None:
            print(f"[SALTA] {bid[:8]}: no esta en markup_notes.json")
            continue
        fname = re.search(r"([^/]+\.xhtml)", path).group(1)
        punto = re.search(r"point\((.*?)\)", path)
        pagina = pagina_de(epub, fname, punto.group(1)) if punto else None
        existe = notion.data_sources.query(
            data_source_id=DS_ID,
            filter={"property": "ID Kobo", "rich_text": {"equals": bid}}).get("results")
        if existe:
            if pagina and not args.dry_run:
                notion.pages.update(page_id=existe[0]["id"], properties={"Página": rt(pagina)})
                print(f"[YA ESTA] {bid[:8]} | pagina rellenada: {pagina}")
            else:
                print(f"[YA ESTA] {bid[:8]} | pagina: {pagina}")
            continue
        capitulo = toc.get(fname, "")
        m = re.search(r"_c(\d{3})_", fname)
        cap_num = int(m.group(1)) if m else None
        fecha = (datetime.fromisoformat(created)
                 .replace(tzinfo=timezone.utc, microsecond=0)
                 .astimezone(TZ).isoformat())
        png = BASE + f"composites/{bid}.png"
        if not os.path.exists(png):
            print(f"[SALTA] {bid[:8]}: falta {png}")
            continue
        print(f"[NUEVA] {bid[:8]} | {data['subrayado'][:35]} | cap: {cap_num} {capitulo} | pag: {pagina} | {prog*100:.1f}% | {fecha}")
        if args.dry_run:
            continue
        file_id, name = upload_png(notion, png)
        props = {
            "Highlight": {"title": [{"text": {"content": data["subrayado"][:2000]}}]},
            "Libro": rt(book_title(db, cid)),
            "Subrayado": rt(data["subrayado"]),
            "Tu nota": rt(data["nota"]),
            "ID Kobo": rt(bid),
            "Capítulo": rt(capitulo),
            "Página": rt(pagina or ""),
            "% del libro": {"number": prog},
            "Fecha": {"date": {"start": fecha}},
            "Imagen": {"files": [{"type": "file_upload", "name": name,
                                  "file_upload": {"id": file_id}}]},
        }
        if cap_num is not None:
            props["Capítulo #"] = {"number": cap_num}
        notion.pages.create(parent={"type": "data_source_id", "data_source_id": DS_ID},
                            properties=props)
        nuevas += 1
    print(f"Listo. Creadas: {nuevas}" + (" (dry-run, no se creo nada)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
