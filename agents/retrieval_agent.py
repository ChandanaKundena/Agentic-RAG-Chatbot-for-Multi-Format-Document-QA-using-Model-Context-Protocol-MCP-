"""Retrieval Agent - Handles embeddings and semantic retrieval"""
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Dict, Any, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
import chromadb
from chromadb.config import Settings

from agents.base_agent import BaseAgent
from mcp.message_bus import MCPMessage, MCPMessageType


class RetrievalAgent(BaseAgent):
    """Handles embedding generation and semantic search"""
    
    def __init__(self):
        super().__init__("RetrievalAgent")
        # Initialize embedding model
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        
        # Initialize ChromaDB
        self.chroma_client = chromadb.Client(Settings(
            chroma_db_impl="duckdb+parquet",
            persist_directory="./chroma_db"
        ))
        
        self.collection = None
        self.chunks_store = []
    
    def handle_message(self, message: MCPMessage):
        """Process incoming MCP messages"""
        if message.type == MCPMessageType.EMBEDDING_REQUEST.value:
            self._create_embeddings(message.payload)
        elif message.type == MCPMessageType.RETRIEVAL_REQUEST.value:
            self._retrieve_context(message.payload)
        elif message.type == MCPMessageType.WIKI_FALLBACK.value:
            self._handle_wiki_fallback(message.payload)
    
    def _create_embeddings(self, payload: Dict):
        """Generate embeddings and store in vector database"""
        chunks = payload.get("chunks", [])
        self.log(f"Creating embeddings for {len(chunks)} chunks")
        
        # Create or get collection
        collection_name = "documents"
        try:
            self.collection = self.chroma_client.get_collection(collection_name)
        except:
            self.collection = self.chroma_client.create_collection(collection_name)
        
        # Generate embeddings in batches
        batch_size = 100
        self.chunks_store = chunks
        
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i+batch_size]
            embeddings = self.embedding_model.encode(batch).tolist()
            
            # Add to ChromaDB
            for j, (chunk, embedding) in enumerate(zip(batch, embeddings)):
                doc_id = f"chunk_{i+j}"
                self.collection.upsert(
                    ids=[doc_id],
                    embeddings=[embedding],
                    metadatas=[{"text": chunk, "index": i+j}],
                    documents=[chunk]
                )
        
        self.log(f"Successfully indexed {len(chunks)} chunks")
        
        # Send completion message
        self.send_message(
            "LLMResponseAgent",
            MCPMessageType.EMBEDDING_RESPONSE.value,
            {"status": "completed", "total_chunks": len(chunks)}
        )
    
    def _retrieve_context(self, payload: Dict):
        """Retrieve relevant chunks for a query"""
        query = payload.get("query", "")
        top_k = payload.get("top_k", 5)
        
        self.log(f"Retrieving for query: {query[:50]}...")
        
        if not self.collection:
            # No documents indexed yet
            self.send_message(
                "LLMResponseAgent",
                MCPMessageType.CONTEXT_RESPONSE.value,
                {
                    "query": query,
                    "top_chunks": [],
                    "has_context": False,
                    "message": "No documents have been uploaded yet."
                }
            )
            return
        
        # Generate query embedding
        query_embedding = self.embedding_model.encode([query]).tolist()
        
        # Search in ChromaDB
        results = self.collection.query(
            query_embeddings=query_embedding,
            n_results=top_k
        )
        
        # Extract top chunks
        top_chunks = []
        sources = []
        
        if results['documents'] and results['documents'][0]:
            for i, doc in enumerate(results['documents'][0]):
                top_chunks.append(doc)
                sources.append({
                    "chunk_id": results['ids'][0][i] if results['ids'] else f"chunk_{i}",
                    "score": float(results['distances'][0][i]) if results['distances'] else 0
                })
        
        self.log(f"Retrieved {len(top_chunks)} relevant chunks")
        
        # Send context to LLM agent
        self.send_message(
            "LLMResponseAgent",
            MCPMessageType.CONTEXT_RESPONSE.value,
            {
                "query": query,
                "top_chunks": top_chunks,
                "sources": sources,
                "has_context": len(top_chunks) > 0
            }
        )
    
    def _handle_wiki_fallback(self, payload: Dict):
        """Handle Wikipedia fallback request"""
        query = payload.get("query", "")
        self.log(f"Processing Wikipedia fallback for: {query}")
        
        # Forward to LLM agent with wiki flag
        self.send_message(
            "LLMResponseAgent",
            MCPMessageType.CONTEXT_RESPONSE.value,
            {
                "query": query,
                "top_chunks": [],
                "has_context": False,
                "use_wiki": True
            }
        )