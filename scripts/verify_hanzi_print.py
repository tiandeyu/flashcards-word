"""Compare a Word-exported A4 PDF with the 2x2 image tables in its DOCX."""
import argparse
import io
from pathlib import Path

import pypdfium2 as pdfium
from docx import Document
from PIL import Image, ImageChops, ImageStat


def verify(docx, pdf_path):
    doc = Document(docx)
    cells_seen = 0
    with pdfium.PdfDocument(pdf_path) as pdf:
        if not doc.tables or len(pdf) != len(doc.tables) or len(pdf) % 2:
            raise ValueError("Expected one page per table and front/back pairs")
        for i, table in enumerate(doc.tables):
            page = pdf[i]
            width, height = page.get_size()
            if abs(width - 595.3) > 1 or abs(height - 841.9) > 1:
                raise ValueError(f"Page {i+1} is not A4 portrait")
            if len(table.rows) != 2 or len(table.columns) != 2:
                raise ValueError(f"Unexpected table on page {i+1}")
            rendered = page.render(scale=1).to_pil().convert("RGB")
            positions = {}
            for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
                left, bottom, right, top = obj.get_bounds()
                col = int(left + right > width)
                row = int(bottom + top < height)
                slot = row * 2 + col
                x = (10 + col * 95) * 72 / 25.4
                y = height - (12 + row * 135) * 72 / 25.4
                if (slot in positions or left < x - .2 or right > x + 269.5
                        or top > y + .2 or bottom < y - 383
                        or abs(right - left - 263.6) > 1
                        or abs(top - bottom - 374.54) > 1):
                    raise ValueError(f"Check clipping on page {i+1}, slot {slot+1}")
                positions[slot] = tuple(map(round, (left, height-top, right, height-bottom)))
            for j, cell in enumerate(table._cells):
                ids = cell._tc.xpath(".//a:blip/@r:embed")
                if not ids and j not in positions:
                    continue
                if len(ids) != 1 or j not in positions:
                    raise ValueError(f"Missing or extra picture at page {i+1}, slot {j+1}")
                actual = rendered.crop(positions[j]).resize((52, 74), Image.Resampling.BOX)
                with Image.open(io.BytesIO(doc.part.related_parts[ids[0]].blob)) as source:
                    source.draft("RGB", (120, 171))
                    ref = source.resize(actual.size, Image.Resampling.BOX).convert("RGB")
                diff = ImageStat.Stat(ImageChops.difference(actual, ref))
                if max(diff.mean) >= 9:
                    raise ValueError(f"Check printed image at page {i+1}, slot {j+1}")
                cells_seen += 1
            page.close()
    print(f"OK {docx.name}: {len(doc.tables)} PDF pages, {cells_seen} image positions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docx", type=Path)
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args()
    verify(args.docx, args.pdf)
