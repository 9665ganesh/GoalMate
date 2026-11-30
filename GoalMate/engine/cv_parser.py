import pymupdf as fitz
from docx import Document
from pathlib import Path


class CVParser:

    def extract_text(self, file_path):
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"CV file not found: {file_path}")

        extension = file_path.suffix.lower()

        if extension == ".pdf":
            return self._extract_pdf(file_path)

        elif extension in [".docx", ".doc"]:
            return self._extract_docx(file_path)

        elif extension == ".txt":
            return file_path.read_text(encoding="utf-8", errors="ignore")

        else:
            # Try reading as text before failing
            try:
                return file_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                raise ValueError("Unsupported CV format. Use PDF, DOCX, DOC or TXT.")

    def _extract_pdf(self, file_path):
        text = []
        try:
            document = fitz.open(file_path)
            for page in document:
                page_text = page.get_text("text")
                if page_text:
                    text.append(page_text)
            document.close()
        except Exception as e:
            print(f"PyMuPDF warning: {e}")

        extracted = "\n".join(text).strip()
        if not extracted:
            # Fallback to pdfplumber or pypdf if fitz returned nothing
            try:
                import pypdf
                reader = pypdf.PdfReader(file_path)
                for page in reader.pages:
                    t = page.extract_text()
                    if t:
                        text.append(t)
                extracted = "\n".join(text).strip()
            except Exception:
                pass

        return extracted

    def _extract_docx(self, file_path):
        text = []
        try:
            document = Document(file_path)
            for paragraph in document.paragraphs:
                if paragraph.text.strip():
                    text.append(paragraph.text)

            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            text.append(cell.text.strip())
        except Exception as e:
            # Fallback text reading for binary word docs if Document fails
            try:
                raw = file_path.read_bytes()
                # extract printable ascii/utf-8 text strings
                import re
                strings = re.findall(rb"[\x20-\x7E]{4,}", raw)
                text = [s.decode("utf-8", errors="ignore") for s in strings]
            except Exception:
                pass

        return "\n".join(text)
