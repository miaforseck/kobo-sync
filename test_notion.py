import os
from datetime import date
from dotenv import load_dotenv
from notion_client import Client

load_dotenv()  # lee tu .env
notion = Client(auth=os.environ["NOTION_TOKEN"])
db_id = os.environ["NOTION_DATABASE_ID"]

page = notion.pages.create(
    parent={"database_id": db_id},
    properties={
        "Highlight": {"title": [{"text": {"content": "Highlight de prueba"}}]},
        "Libro": {"rich_text": [{"text": {"content": "Libro de prueba"}}]},
        "Nota": {"rich_text": [{"text": {"content": "Si ves esto, la conexión funciona"}}]},
        "Fecha": {"date": {"start": date.today().isoformat()}},
    },
)
print("Listo:", page["url"])
