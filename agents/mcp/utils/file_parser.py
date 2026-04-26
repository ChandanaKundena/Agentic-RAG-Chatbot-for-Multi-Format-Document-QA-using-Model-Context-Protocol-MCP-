"""Multi-format document parser"""
import os
from typing import List
import PyPDF2
import docx
from pptx import Presentation
import pandas as pd
import csv
from io import StringIO


class FileParser:
    """Parse various document formats and extract text"""
    
    def parse_file(self, file, file_ext: str) -> str:
        """Parse file based on extension"""
        if file_ext == 'pdf':
            return self._parse_pdf(file)
        elif file_ext == 'docx':
            return self._parse_docx(file)
        elif file_ext == 'pptx':
            return self._parse_pptx(file)
        elif file_ext == 'csv':
            return self._parse_csv(file)
        elif file_ext == 'xlsx' or file_ext == 'xls':
            return self._parse_excel(file)
        elif file_ext == 'txt' or file_ext == 'md':
            return self._parse_text(file)
        else:
            raise ValueError(f"Unsupported file format: {file_ext}")
    
    def _parse_pdf(self, file) -> str:
        """Extract text from PDF"""
        text = ""
        pdf_reader = PyPDF2.PdfReader(file)
        for page in pdf_reader.pages:
            text += page.extract_text()
        return text
    
    def _parse_docx(self, file) -> str:
        """Extract text from DOCX"""
        doc = docx.Document(file)
        text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
        return text
    
    def _parse_pptx(self, file) -> str:
        """Extract text from PPTX"""
        prs = Presentation(file)
        text = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    text.append(shape.text)
        return "\n".join(text)
    
    def _parse_csv(self, file) -> str:
        """Extract text from CSV"""
        content = file.read().decode('utf-8')
        csv_reader = csv.reader(StringIO(content))
        text = []
        for row in csv_reader:
            text.append(", ".join(row))
        return "\n".join(text)
    
    def _parse_excel(self, file) -> str:
        """Extract text from Excel"""
        df = pd.read_excel(file)
        return df.to_string()
    
    def _parse_text(self, file) -> str:
        """Extract text from TXT/Markdown"""
        return file.read().decode('utf-8')
    
    def chunk_text(self, text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        """Split text into overlapping chunks"""
        words = text.split()
        chunks = []
        
        for i in range(0, len(words), chunk_size - overlap):
            chunk = " ".join(words[i:i + chunk_size])
            if chunk:
                chunks.append(chunk)
        
        return chunks