from pathlib import Path
from textwrap import wrap

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "sample_data"


def render_markdown(source: Path, destination: Path) -> None:
    pdf = canvas.Canvas(str(destination), pagesize=LETTER)
    width, height = LETTER
    cursor_y = height - 48

    def draw(text: str, size: int = 11, gap: int = 16) -> None:
        nonlocal cursor_y
        pdf.setFont("Helvetica", size)
        for line in wrap(text, 96):
            if cursor_y < 48:
                pdf.showPage()
                cursor_y = height - 48
                pdf.setFont("Helvetica", size)
            pdf.drawString(48, cursor_y, line)
            cursor_y -= gap

    for raw_line in source.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            cursor_y -= 8
            continue
        if line.startswith("#"):
            draw(line.lstrip("# ").strip(), size=16, gap=20)
            continue
        draw(line)

    pdf.save()


if __name__ == "__main__":
    render_markdown(SOURCE_DIR / "sample_patent.md", SOURCE_DIR / "sample_patent.pdf")
    render_markdown(
        SOURCE_DIR / "sample_product_documentation.md",
        SOURCE_DIR / "sample_product_documentation.pdf",
    )
