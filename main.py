"""Resize a PDF's pages to fit on 8.5x11 landscape paper, scaling hyperlink
annotations (and page boxes) by the exact same transform as the page content
so links stay aligned with the text/graphics they point to.
"""

import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import ArrayObject, FloatObject, NameObject, RectangleObject

# 8.5" x 11" landscape, in PDF points (1 in = 72 pt)
TARGET_LONG_EDGE = 11 * 72.0
TARGET_SHORT_EDGE = 8.5 * 72.0


def transform_point(transform, x, y):
    return transform.apply_on((float(x), float(y)))


def resize_page(page):
    mediabox = page.mediabox
    llx, lly, urx, ury = (float(v) for v in mediabox)
    width = urx - llx
    height = ury - lly
    if width <= 0 or height <= 0:
        return

    # /Rotate affects only how the page is *displayed*, not the coordinate
    # space content/annotations live in. Pick the target box dimensions (in
    # that same un-rotated space) so the page appears as 11x8.5 landscape
    # once rotation is applied on display.
    rotation = int(page.get("/Rotate", 0)) % 360
    if rotation in (90, 270):
        box_w, box_h = TARGET_SHORT_EDGE, TARGET_LONG_EDGE
    else:
        box_w, box_h = TARGET_LONG_EDGE, TARGET_SHORT_EDGE

    scale = min(box_w / width, box_h / height)
    new_w = width * scale
    new_h = height * scale
    offset_x = (box_w - new_w) / 2
    offset_y = (box_h - new_h) / 2

    # Point transform: p' = (p - (llx, lly)) * scale + (offset_x, offset_y)
    tx = offset_x - llx * scale
    ty = offset_y - lly * scale
    transform = Transformation().scale(scale).translate(tx, ty)

    # Scale/reposition the page content itself.
    page.add_transformation(transform)

    new_box = RectangleObject((0, 0, box_w, box_h))
    page.mediabox = new_box
    page.cropbox = new_box
    for box_name in ("/TrimBox", "/ArtBox", "/BleedBox"):
        if box_name in page:
            bx1, by1, bx2, by2 = (float(v) for v in page[box_name])
            nx1, ny1 = transform_point(transform, bx1, by1)
            nx2, ny2 = transform_point(transform, bx2, by2)
            page[NameObject(box_name)] = RectangleObject(
                (min(nx1, nx2), min(ny1, ny2), max(nx1, nx2), max(ny1, ny2))
            )

    # Scale/reposition hyperlink (and other) annotations with the identical
    # transform, so the clickable areas stay lined up with the content.
    annots = page.get("/Annots")
    if annots:
        for annot_ref in annots:
            annot = annot_ref.get_object()

            if "/Rect" in annot:
                x1, y1, x2, y2 = (float(v) for v in annot["/Rect"])
                nx1, ny1 = transform_point(transform, x1, y1)
                nx2, ny2 = transform_point(transform, x2, y2)
                annot[NameObject("/Rect")] = RectangleObject(
                    (min(nx1, nx2), min(ny1, ny2), max(nx1, nx2), max(ny1, ny2))
                )

            if "/QuadPoints" in annot:
                quad = [float(v) for v in annot["/QuadPoints"]]
                new_quad = []
                for i in range(0, len(quad) - 1, 2):
                    nx, ny = transform_point(transform, quad[i], quad[i + 1])
                    new_quad.extend([nx, ny])
                annot[NameObject("/QuadPoints")] = ArrayObject(
                    FloatObject(v) for v in new_quad
                )


def resize_pdf(input_path: Path) -> Path:
    reader = PdfReader(str(input_path))
    writer = PdfWriter()
    writer.append(reader)

    for page in writer.pages:
        resize_page(page)

    output_path = input_path.with_name(input_path.stem + "_resized" + input_path.suffix)
    with open(output_path, "wb") as f:
        writer.write(f)
    return output_path


def main():
    root = tk.Tk()
    root.withdraw()

    input_path = filedialog.askopenfilename(
        title="Select PDF to resize",
        filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
    )
    if not input_path:
        return

    input_path = Path(input_path)
    try:
        output_path = resize_pdf(input_path)
    except Exception as exc:
        traceback.print_exc()
        messagebox.showerror("Resize failed", f"Could not resize PDF:\n{exc}")
        return

    messagebox.showinfo("Resize complete", f"Saved resized PDF to:\n{output_path}")


if __name__ == "__main__":
    main()
