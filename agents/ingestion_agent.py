"""Ingestion Agent - Parses and preprocesses documents"""
import os
from typing import List, Dict, Any
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.base_agent import BaseAgent
from mcp.message_bus import MCPMessage, MCPMessageType
from utils.file_parser import FileParser


class IngestionAgent(BaseAgent):
    """Handles document parsing and preprocessing"""
    
    def __init__(self):
        super().__init__("IngestionAgent")
        self.parser = FileParser()
        self.parsed_documents: Dict[str, List[str]] = {}
    
    def handle_message(self, message: MCPMessage):
        """Process incoming MCP messages"""
        if message.type == MCPMessageType.DOCUMENT_UPLOAD.value:
            self._process_documents(message.payload.get("files", []))
        elif message.type == MCPMessageType.PROCESS_REQUEST.value:
            self._reprocess_documents(message.payload)
    
    def _process_documents(self, files: List[Any]):
        """Parse uploaded files and extract text chunks"""
        self.log(f"Processing {len(files)} documents")
        
        all_chunks = []
        document_metadata = []
        
        for file in files:
            try:
                # Parse file based on extension
                file_ext = file.name.split('.')[-1].lower()
                content = self.parser.parse_file(file, file_ext)
                
                # Split into chunks
                chunks = self.parser.chunk_text(content)
                
                all_chunks.extend(chunks)
                document_metadata.append({
                    "filename": file.name,
                    "chunks": len(chunks),
                    "total_chars": len(content)
                })
                
                self.log(f"Parsed {file.name}: {len(chunks)} chunks")
                
            except Exception as e:
                self.log(f"Error parsing {file.name}: {str(e)}")
                self.send_message(
                    "RetrievalAgent",
                    MCPMessageType.ERROR.value,
                    {"error": f"Failed to parse {file.name}: {str(e)}"}
                )
        
        # Send parsed chunks to RetrievalAgent
        if all_chunks:
            self.send_message(
                "RetrievalAgent",
                MCPMessageType.EMBEDDING_REQUEST.value,
                {
                    "chunks": all_chunks,
                    "metadata": document_metadata,
                    "total_chunks": len(all_chunks)
                }
            )
    
    def _reprocess_documents(self, payload: Dict):
        """Reprocess existing documents"""
        pass