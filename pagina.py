import re, zipfile
from lxml import etree

PB = "{http://www.idpf.org/2007/ops}type"


def _children(el):
    """childNodes estilo DOM (1-based): texto y elementos, en orden."""
    out = []
    if el.text:
        out.append(("text", el.text))
    for c in el:
        if not isinstance(c.tag, str):  # comentarios
            if c.tail:
                out.append(("text", c.tail))
            continue
        out.append(("el", c))
        if c.tail:
            out.append(("text", c.tail))
    return out


def pagina_de(epub_path, xhtml_name, point):
    """point = '/1/4/2/7/3:244' (StartContainerPath de Kobo).
    Devuelve la pagina impresa (title del ultimo pagebreak antes del punto) o None."""
    z = zipfile.ZipFile(epub_path)
    name = next(n for n in z.namelist() if n.endswith("/" + xhtml_name) or n == xhtml_name)
    root = etree.fromstring(z.read(name), etree.XMLParser(recover=True))
    steps = [int(s) for s in re.match(r"/([\d/]+)", point).group(1).split("/")][1:]
    state = {"pb": None, "plate": None, "done": False}

    def walk(el, path):
        for i, (kind, obj) in enumerate(_children(el), 1):
            p = path + [i]
            if kind == "el" and obj.get(PB) == "pagebreak":
                state["pb"] = obj.get("title")
            if kind == "el":
                m = re.fullmatch(r"plate(\d+)", obj.get("id") or "")
                if m:
                    state["plate"] = m.group(1)
            if p == steps:
                state["done"] = True
                return
            if kind == "el":
                walk(obj, p)
                if state["done"]:
                    return

    walk(root, [])
    if not state["done"]:
        return None
    # En las laminas el EPUB no numera paginas: se usa el numero de lamina.
    if state["plate"]:
        return f"Lámina {state['plate']}"
    return state["pb"]


# ---------------------------------------------------------------- capitulo
import functools, os


@functools.lru_cache(maxsize=8)
def _toc(epub_path):
    z = zipfile.ZipFile(epub_path)
    navname = next((n for n in z.namelist() if n.lower().endswith(".xhtml") and "nav" in n.lower()), None)
    out = {}
    if not navname:
        return out
    nav = z.read(navname).decode("utf8", "ignore")
    m = re.search(r'<nav[^>]*epub:type="toc".*?</nav>', nav, re.S)
    if not m:
        return out
    for href, txt in re.findall(r'<a[^>]*href="([^"#]+)[^"]*"[^>]*>(.*?)</a>', m.group(0), re.S):
        out[href.split("/")[-1]] = re.sub(r"<[^>]+>", "", txt).strip()
    return out


def capitulo_de(epub_path, xhtml_name):
    """(numero o None, titulo) segun el indice del EPUB. El numero sale de nombres tipo ..._c003_..."""
    titulo = _toc(epub_path).get(xhtml_name, "")
    m = re.search(r"_c(\d{3})_", xhtml_name)
    return (int(m.group(1)) if m else None), titulo


def ubicacion(books_dir, volume_id, start_path, progreso):
    """Devuelve dict con las columnas de ubicacion que se pueden calcular.
    Si el EPUB no esta en books_dir, solo devuelve el %."""
    out = {}
    if progreso is not None:
        out["% del libro"] = float(progreso)
    epub = os.path.join(books_dir, os.path.basename(volume_id or ""))
    m = re.search(r"([^/]+\.xhtml)", start_path or "")
    if not (os.path.isfile(epub) and m):
        return out
    fname = m.group(1)
    num, titulo = capitulo_de(epub, fname)
    if titulo:
        out["Capítulo"] = titulo
    if num is not None:
        out["Capítulo #"] = num
    pt = re.search(r"point\((.*?)\)", start_path)
    if pt:
        pag = pagina_de(epub, fname, pt.group(1))
        if pag:
            out["Página"] = pag
    return out
