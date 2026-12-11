"""Step 2-3 of the Prism Pass: read a PDF and cut it into blocks (paragraphs, equations, headings...).

Uses pdfplumber (MIT licence, small install) for digital PDFs. Scanned pages and complex layouts
will need Docling + OCR later; the rest of the pipeline does not care which parser made the blocks.

Boxes are stored as FRACTIONS of the page (0 to 1), so the PDF viewer can draw colours at any zoom."""
from dataclasses import dataclass, field
from pathlib import Path
import pdfplumber

FOOTER_ZONE_PT = 55      # blocks this close to the bottom edge are page numbers/footers, so we drop them
LINE_TOLERANCE = 2.5     # words whose tops differ by less than this are on the same line


@dataclass
class Block:
    page: int
    x0: float; y0: float; x1: float; y1: float   # fractions of the page (0-1)
    text: str
    size: float
    bold: bool
    chunk_type: str = "paragraph"
    raw: tuple = field(default=(0, 0, 0, 0), repr=False)  # absolute points, used for classification
    bboxes: list[dict] = field(default_factory=list, repr=False)


def _lines(page):
    words = page.extract_words(extra_attrs=["size", "fontname"], keep_blank_chars=False, use_text_flow=False)
    words.sort(key=lambda w: (round(w["top"]), w["x0"]))
    lines, cur = [], []
    for w in words:
        if cur and abs(w["top"] - cur[0]["top"]) > LINE_TOLERANCE:
            lines.append(cur); cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    out = []
    for ws in lines:
        ws.sort(key=lambda w: w["x0"])
        out.append({
            "text": " ".join(w["text"] for w in ws),
            "x0": min(w["x0"] for w in ws), "x1": max(w["x1"] for w in ws),
            "top": min(w["top"] for w in ws), "bottom": max(w["bottom"] for w in ws),
            "size": max(w["size"] for w in ws),
            "bold": all("bold" in w["fontname"].lower() for w in ws),
        })
    return out


def _group(lines):
    """Join consecutive lines into one block unless there is a visible gap or a style change."""
    blocks, cur = [], []
    for ln in lines:
        if cur:
            prev = cur[-1]
            gap = ln["top"] - prev["bottom"]
            style_change = ln["bold"] != prev["bold"] or abs(ln["size"] - prev["size"]) > 1.0
            if gap > 0.8 * prev["size"] or style_change:
                blocks.append(cur); cur = []
        cur.append(ln)
    if cur:
        blocks.append(cur)
    return blocks


def _classify(text: str, size: float, bold: bool, x0: float, x1: float, page_w: float, left: float, right: float) -> str:
    if size >= 17:
        return "title"
    if bold:
        return "heading"
    if text.lower().startswith("example"):
        return "example"
    width = x1 - x0
    centred = abs(((x0 + x1) / 2) - page_w / 2) < 0.06 * page_w and width < 0.75 * (right - left)
    if centred and "=" in text and len(text) <= 90:
        return "equation"
    return "paragraph"


def _is_page_continuation(previous: Block, current: Block) -> bool:
    return (
        current.page == previous.page + 1
        and previous.chunk_type == current.chunk_type == "paragraph"
        and previous.bold == current.bold
        and abs(previous.size - current.size) <= 1.0
        and previous.y1 >= 0.75
        and current.y0 <= 0.25
        and abs(previous.x0 - current.x0) <= 0.03
        and not previous.text.rstrip().endswith((".", "!", "?", ";", ":"))
        and bool(current.text)
        and current.text[0].islower()
    )


def parse_pdf(path: str | Path) -> list[Block]:
    blocks: list[Block] = []
    with pdfplumber.open(str(path)) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            W, H = float(page.width), float(page.height)
            lines = [l for l in _lines(page) if l["bottom"] < H - FOOTER_ZONE_PT]
            if not lines:
                continue
            left = min(l["x0"] for l in lines); right = max(l["x1"] for l in lines)
            for grp in _group(lines):
                text = " ".join(l["text"] for l in grp)
                x0 = min(l["x0"] for l in grp); x1 = max(l["x1"] for l in grp)
                top = min(l["top"] for l in grp); bottom = max(l["bottom"] for l in grp)
                size = max(l["size"] for l in grp); bold = all(l["bold"] for l in grp)
                bbox = {"page": pno, "x0": x0 / W, "y0": top / H, "x1": x1 / W, "y1": bottom / H}
                blocks.append(Block(
                    page=pno, x0=x0 / W, y0=top / H, x1=x1 / W, y1=bottom / H,
                    text=text, size=size, bold=bold,
                    chunk_type=_classify(text, size, bold, x0, x1, W, left, right),
                    raw=(x0, top, x1, bottom),
                    bboxes=[bbox],
                ))

    merged: list[Block] = []
    for block in blocks:
        if merged and _is_page_continuation(merged[-1], block):
            merged[-1].text = f"{merged[-1].text.rstrip()} {block.text.lstrip()}"
            merged[-1].bboxes.extend(block.bboxes)
        else:
            merged.append(block)
    return merged


def page_count(path: str | Path) -> int:
    with pdfplumber.open(str(path)) as pdf:
        return len(pdf.pages)
