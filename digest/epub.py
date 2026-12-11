"""A small, dependency-free EPUB 3 writer (with an EPUB 2 table of contents for older readers)
and the OPDS catalog the Xteink X3 browses. Kept deliberately simple: no images, no fonts,
one XHTML file per section, so it stays light for the X3's small memory."""
import uuid
import zipfile
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from .render import CSS, FOOTER

NS_UUID = uuid.UUID("6f1b8f8e-5a51-4c7e-9d0a-6b0f3d1c2e11")


def _xhtml(title: str, body: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">
<head><meta charset="utf-8"/><title>{escape(title)}</title>
<link rel="stylesheet" type="text/css" href="style.css"/></head>
<body>
{body}
</body></html>"""


def write_epub(path: Path, book_title: str, date_id: str, date_label: str, minutes: int,
               chapters: list[dict]) -> None:
    uid = f"urn:uuid:{uuid.uuid5(NS_UUID, date_id)}"
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # First chapter carries the masthead; last one the footer.
    files = []
    for i, ch in enumerate(chapters, 1):
        body = ch["html"]
        if i == 1:
            body = (f"<h1>{escape(book_title)}</h1>\n"
                    f'<p class="meta">{escape(date_label)} · {minutes} min read</p>\n' + body)
        if i == len(chapters):
            body += f'\n<p class="src">{FOOTER}</p>'
        files.append({"name": f"c{i:02d}.xhtml", "id": f"c{i:02d}", "title": ch["title"],
                      "xhtml": _xhtml(ch["title"], body)})

    manifest = "\n".join(
        f'    <item id="{f["id"]}" href="{f["name"]}" media-type="application/xhtml+xml"/>' for f in files)
    spine = "\n".join(f'    <itemref idref="{f["id"]}"/>' for f in files)
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="en">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{uid}</dc:identifier>
    <dc:title>{escape(book_title)}</dc:title>
    <dc:creator>Morning Edition</dc:creator>
    <dc:language>en</dc:language>
    <dc:date>{date_id}</dc:date>
    <meta property="dcterms:modified">{modified}</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="css" href="style.css" media-type="text/css"/>
{manifest}
  </manifest>
  <spine toc="ncx">
{spine}
  </spine>
</package>"""

    nav_items = "\n".join(f'      <li><a href="{f["name"]}">{escape(f["title"])}</a></li>' for f in files)
    nav = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">
<head><meta charset="utf-8"/><title>Contents</title></head>
<body>
  <nav epub:type="toc" id="toc"><h1>Contents</h1>
    <ol>
{nav_items}
    </ol>
  </nav>
</body></html>"""

    points = "\n".join(
        f'    <navPoint id="np{i}" playOrder="{i}"><navLabel><text>{escape(f["title"])}</text></navLabel>'
        f'<content src="{f["name"]}"/></navPoint>' for i, f in enumerate(files, 1))
    ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head><meta name="dtb:uid" content="{uid}"/><meta name="dtb:depth" content="1"/>
  <meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>
  <docTitle><text>{escape(book_title)}</text></docTitle>
  <navMap>
{points}
  </navMap>
</ncx>"""

    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/nav.xhtml", nav, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/toc.ncx", ncx, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/style.css", CSS, compress_type=zipfile.ZIP_DEFLATED)
        for f in files:
            z.writestr(f"OEBPS/{f['name']}", f["xhtml"], compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(path)


def render_opds(title: str, base: str, issues: list[dict]) -> str:
    """OPDS 1.2 acquisition feed. issues: newest first, dicts with date_id, title, minutes, updated (ISO)."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entries = []
    for it in issues:
        href = f"{base}epub/morning-edition-{it['date_id']}.epub"
        entries.append(f"""  <entry>
    <title>{escape(it['title'])}</title>
    <id>urn:morning-edition:{it['date_id']}</id>
    <updated>{it.get('updated', now)}</updated>
    <author><name>Morning Edition</name></author>
    <dc:language>en</dc:language>
    <dc:issued>{it['date_id']}</dc:issued>
    <summary>{it.get('minutes', '?')} min read</summary>
    <link rel="http://opds-spec.org/acquisition" href="{escape(href)}" type="application/epub+zip"/>
  </entry>""")
    self_href = f"{base}opds.xml"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/terms/" xmlns:opds="http://opds-spec.org/2010/catalog">
  <id>urn:morning-edition:catalog</id>
  <title>{escape(title)}</title>
  <updated>{now}</updated>
  <author><name>Morning Edition</name></author>
  <link rel="self" href="{escape(self_href)}" type="application/atom+xml;profile=opds-catalog;kind=acquisition"/>
  <link rel="start" href="{escape(self_href)}" type="application/atom+xml;profile=opds-catalog;kind=acquisition"/>
{chr(10).join(entries)}
</feed>
"""
