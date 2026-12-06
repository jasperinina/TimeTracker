"""Минимальный генератор файлов draw.io и экспорт в PNG через draw.io desktop."""

import subprocess
from html import escape
from pathlib import Path
from xml.sax.saxutils import quoteattr

DRAWIO_EXE = Path.home() / "AppData/Local/Programs/draw.io/draw.io.exe"
FONT = "fontFamily=Times New Roman;fontSize=13;"


class Diagram:
    def __init__(self, name: str):
        self.name = name
        self.cells: list[str] = []
        self._n = 0

    def _id(self):
        self._n += 1
        return f"c{self._n}"

    def node(self, label, x, y, w, h, style="", html=True, parent="1"):
        cid = self._id()
        style = FONT + ("html=1;whiteSpace=wrap;" if html else "") + style
        self.cells.append(
            f'<mxCell id="{cid}" value={quoteattr(label)} style={quoteattr(style)} '
            f'vertex="1" parent="{parent}"><mxGeometry x="{x}" y="{y}" width="{w}" '
            f'height="{h}" as="geometry"/></mxCell>'
        )
        return cid

    def edge(self, src=None, tgt=None, label="", style="", src_pt=None, tgt_pt=None, points=()):
        cid = self._id()
        style = FONT + "html=1;rounded=0;" + style
        attrs = f'id="{cid}" value={quoteattr(label)} style={quoteattr(style)} edge="1" parent="1"'
        if src:
            attrs += f' source="{src}"'
        if tgt:
            attrs += f' target="{tgt}"'
        geo = ""
        if src_pt:
            geo += f'<mxPoint x="{src_pt[0]}" y="{src_pt[1]}" as="sourcePoint"/>'
        if tgt_pt:
            geo += f'<mxPoint x="{tgt_pt[0]}" y="{tgt_pt[1]}" as="targetPoint"/>'
        if points:
            geo += '<Array as="points">' + "".join(
                f'<mxPoint x="{px}" y="{py}"/>' for px, py in points
            ) + "</Array>"
        self.cells.append(
            f'<mxCell {attrs}><mxGeometry relative="1" as="geometry">{geo}</mxGeometry></mxCell>'
        )
        return cid

    def xml(self):
        body = "".join(self.cells)
        return (
            f'<mxfile><diagram name={quoteattr(self.name)}><mxGraphModel grid="0" '
            f'background="#ffffff"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
            f"{body}</root></mxGraphModel></diagram></mxfile>"
        )

    def save(self, out_dir: Path, stem: str):
        out_dir.mkdir(parents=True, exist_ok=True)
        src = out_dir / f"{stem}.drawio"
        src.write_text(self.xml(), encoding="utf-8")
        png = out_dir / f"{stem}.png"
        subprocess.run(
            [str(DRAWIO_EXE), "-x", "-f", "png", "-s", "2", "-b", "10", "-o", str(png), str(src)],
            check=True,
            capture_output=True,
        )
        return png


def table_label(title, rows, note=""):
    """HTML-подпись для таблицы ER-диаграммы."""
    head = f"<b>{escape(title)}</b>" + (f" <i>{escape(note)}</i>" if note else "")
    lines = "<br>".join(escape(r) for r in rows)
    return f'<div style="text-align:center">{head}</div><hr>{lines}'
