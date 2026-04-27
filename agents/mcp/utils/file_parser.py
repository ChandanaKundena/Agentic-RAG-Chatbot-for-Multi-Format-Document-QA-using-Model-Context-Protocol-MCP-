"""Multi-format document parser — fixed and cleaned"""
import os
from typing import List
from io import BytesIO, StringIO
import csv

import fitz  # PyMuPDF
from docx import Document
from pptx import Presentation
import pandas as pd


class FileParser:
    """Parse various document formats and extract text"""

    def parse_file(self, file_bytes: bytes, file_ext: str) -> str:
        """Parse a file (as raw bytes) based on extension and return extracted text."""
        file_ext = file_ext.lower().strip(".")

        if file_ext == "pdf":
            return self._parse_pdf(file_bytes)
        elif file_ext == "docx":
            return self._parse_docx(file_bytes)
        elif file_ext == "pptx":
            return self._parse_pptx(file_bytes)
        elif file_ext == "csv":
            return self._parse_csv(file_bytes)
        elif file_ext in ("xlsx", "xls"):
            return self._parse_excel(file_bytes)
        elif file_ext in ("txt", "md", "markdown"):
            return self._parse_text(file_bytes)
        else:
            raise ValueError(f"Unsupported file format: .{file_ext}")

    # -------------------------------------------------------------------------
    # Format-specific parsers
    # -------------------------------------------------------------------------

    def _parse_pdf(self, file_bytes: bytes) -> str:
        """Extract text from PDF using PyMuPDF"""
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            pages = []
            for page_num in range(len(doc)):
                page_text = doc[page_num].get_text()
                if page_text.strip():
                    pages.append(f"--- Page {page_num + 1} ---\n{page_text}")
            doc.close()
            return "\n\n".join(pages)
        except Exception as e:
            raise Exception(f"Error parsing PDF: {e}")

    def _parse_docx(self, file_bytes: bytes) -> str:
        """Extract text from DOCX"""
        try:
            doc = Document(BytesIO(file_bytes))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n".join(paragraphs)
        except Exception as e:
            raise Exception(f"Error parsing DOCX: {e}")

    def _parse_pptx(self, file_bytes: bytes) -> str:
        """Extract text from PPTX"""
        try:
            prs = Presentation(BytesIO(file_bytes))
            slides_text = []
            for slide_num, slide in enumerate(prs.slides, 1):
                slide_content = [f"--- Slide {slide_num} ---"]
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_content.append(shape.text.strip())
                if len(slide_content) > 1:
                    slides_text.append("\n".join(slide_content))
            return "\n\n".join(slides_text)
        except Exception as e:
            raise Exception(f"Error parsing PPTX: {e}")

    def _parse_csv(self, file_bytes: bytes) -> str:
        """Extract text from CSV"""
        try:
            content = file_bytes.decode("utf-8", errors="replace")
            reader = csv.reader(StringIO(content))
            rows = [", ".join(row) for row in reader if row]
            return "\n".join(rows)
        except Exception as e:
            raise Exception(f"Error parsing CSV: {e}")

    def _parse_excel(self, file_bytes: bytes) -> str:
        """Extract text from Excel (XLSX/XLS)"""
        try:
            df = pd.read_excel(BytesIO(file_bytes))
            return df.to_string(index=False)
        except Exception as e:
            raise Exception(f"Error parsing Excel: {e}")

    def _parse_text(self, file_bytes: bytes) -> str:
        """Extract text from TXT/Markdown"""
        try:
            return file_bytes.decode("utf-8", errors="replace")
        except Exception as e:
            raise Exception(f"Error parsing TXT/MD: {e}")

    # -------------------------------------------------------------------------
    # Chunking
    # -------------------------------------------------------------------------

    def chunk_text(self, text: str, chunk_size: int = 800, overlap: int = 150) -> List[str]:
        """
        Split text into overlapping word-level chunks for embedding.

        Args:
            text: Raw extracted text.
            chunk_size: Max words per chunk.
            overlap: Words to carry over between consecutive chunks.

        Returns:
            List of text chunks.
        """
        words = text.split()
        if not words:
            return []

        chunks = []
        step = max(1, chunk_size - overlap)

        for i in range(0, len(words), step):
            chunk_words = words[i : i + chunk_size]
            chunk = " ".join(chunk_words).strip()
            if chunk:
                chunks.append(chunk)

        return chunks