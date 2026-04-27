"""Ingestion Agent — Parses, preprocesses, and chunks documents"""
from typing import List, Dict, Any
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.base_agent import BaseAgent
from agents.mcp.message_bus import MCPMessage, MCPMessageType, create_mcp_message
from agents.mcp.utils.file_parser import FileParser


class IngestionAgent(BaseAgent):
    """Handles document parsing, preprocessing, and chunking via MCP"""

    def __init__(self):
        super().__init__("IngestionAgent")
        self.parser = FileParser()
        self.processed_documents: Dict[str, Dict[str, Any]] = {}

    # -------------------------------------------------------------------------
    # MCP message handler
    # -------------------------------------------------------------------------

    def handle_message(self, message: MCPMessage):
        """Dispatch incoming MCP messages"""
        if message.type == MCPMessageType.DOCUMENT_UPLOAD.value:
            self._process_documents(message)

    # -------------------------------------------------------------------------
    # Core pipeline
    # -------------------------------------------------------------------------

    def process_files(self, files: List[Dict]) -> Dict[str, Any]:
        """
        Public synchronous interface used by CoordinatorAgent.

        Args:
            files: list of dicts — {"filename": str, "bytes": bytes}

        Returns:
            dict with keys: all_chunks, documents, errors, chunk_count, document_count
        """
        all_chunks: List[Dict[str, str]] = []
        document_metadata: List[Dict[str, Any]] = []
        errors: List[str] = []

        for file_info in files:
            filename = file_info.get("filename", "unknown")
            file_bytes = file_info.get("bytes", b"")
            file_ext = filename.rsplit(".", 1)[-1].lower()

            try:
                if not file_bytes:
                    errors.append(f"{filename}: Empty file")
                    continue

                # Parse
                content: str = self.parser.parse_file(file_bytes, file_ext)

                if not content or not content.strip():
                    errors.append(f"{filename}: No text extracted")
                    continue

                # Chunk
                chunks: List[str] = self.parser.chunk_text(
                    content, chunk_size=800, overlap=150
                )

                if not chunks:
                    errors.append(f"{filename}: Could not chunk content")
                    continue

                doc_meta = {
                    "filename": filename,
                    "file_type": file_ext,
                    "total_characters": len(content),
                    "chunk_count": len(chunks),
                }
                self.processed_documents[filename] = {**doc_meta, "chunks": chunks}
                document_metadata.append(doc_meta)

                for chunk in chunks:
                    all_chunks.append({"text": chunk, "source": filename})

                self.log(
                    f"✓ Parsed '{filename}': {len(chunks)} chunks "
                    f"({len(content):,} chars)"
                )

            except Exception as e:
                error_msg = f"{filename}: {e}"
                errors.append(error_msg)
                self.log(f"✗ Error processing {filename}: {e}")

        result = {
            "all_chunks": all_chunks,
            "documents": document_metadata,
            "errors": errors,
            "chunk_count": len(all_chunks),
            "document_count": len(document_metadata),
        }

        if errors:
            self.log(f"⚠ Completed with {len(errors)} error(s): {errors}")

        return result

    # -------------------------------------------------------------------------
    # MCP-driven pipeline (triggered via message bus)
    # -------------------------------------------------------------------------

    def _process_documents(self, message: MCPMessage):
        """Handle MCP DOCUMENT_UPLOAD — calls process_files and forwards result"""
        files = message.payload.get("files", [])
        trace_id = message.trace_id

        self.log(f"Processing {len(files)} file(s) via MCP (trace={trace_id})")

        result = self.process_files(files)
        result["trace_id"] = trace_id

        if result["all_chunks"]:
            self.send_message(
                receiver="RetrievalAgent",
                msg_type=MCPMessageType.INGEST_RESPONSE.value,
                payload=result,
            )
            self.log(
                f"✓ Forwarded {result['chunk_count']} chunks to RetrievalAgent"
            )
        else:
            self.send_message(
                receiver="UI",
                msg_type=MCPMessageType.ERROR.value,
                payload={
                    "trace_id": trace_id,
                    "error": "Failed to extract text from all documents",
                    "details": result["errors"],
                },
            )