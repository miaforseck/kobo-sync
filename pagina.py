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
