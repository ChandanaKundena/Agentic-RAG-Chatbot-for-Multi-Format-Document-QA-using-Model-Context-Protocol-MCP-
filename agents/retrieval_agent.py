"""Retrieval Agent — Handles embeddings and semantic search via ChromaDB"""
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Dict, Any, Optional

from agents.base_agent import BaseAgent
from agents.mcp.message_bus import MCPMessage, MCPMessageType


class RetrievalAgent(BaseAgent):
    """Generates embeddings and performs semantic retrieval using ChromaDB"""

    COLLECTION_NAME = "rag_documents"

    def __init__(self):
        super().__init__("RetrievalAgent")
        self.embedding_model = None
        self.chroma_client = None
        self.collection = None
        self._init_models()

    # -------------------------------------------------------------------------
    # Initialisation
    # -------------------------------------------------------------------------

    def _init_models(self):
        try:
            from sentence_transformers import SentenceTransformer
            self.embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
            self.log("✓ Loaded SentenceTransformer (all-MiniLM-L6-v2)")
        except Exception as e:
            self.log(f"✗ Error loading embedding model: {e}")

        try:
            import chromadb
            self.chroma_client = chromadb.EphemeralClient()
            self.log("✓ Initialized ChromaDB (ephemeral)")
        except Exception as e:
            self.log(f"✗ Error initializing ChromaDB: {e}")

    # -------------------------------------------------------------------------
    # MCP message handler
    # -------------------------------------------------------------------------

    def handle_message(self, message: MCPMessage):
        if message.type == MCPMessageType.INGEST_RESPONSE.value:
            self._create_embeddings(message)
        elif message.type == MCPMessageType.RETRIEVAL_REQUEST.value:
            self._retrieve_context(message)

    # -------------------------------------------------------------------------
    # Public synchronous API (used by CoordinatorAgent)
    # -------------------------------------------------------------------------

    def index_chunks(self, all_chunks: List[Dict[str, str]]) -> Dict[str, Any]:
        """
        Generate embeddings and store chunks in ChromaDB.

        Args:
            all_chunks: list of {"text": str, "source": str}

        Returns:
            dict with keys: success, indexed_chunks, error (if failed)
        """
        if not all_chunks:
            return {"success": False, "error": "No chunks provided", "indexed_chunks": 0}

        if not self.embedding_model or not self.chroma_client:
            return {"success": False, "error": "Models not initialized", "indexed_chunks": 0}

        try:
            # Reset collection — delete and recreate so re-uploads work cleanly
            try:
                self.chroma_client.delete_collection(self.COLLECTION_NAME)
            except Exception:
                pass  # Collection may not exist yet — that's fine
            self.collection = self.chroma_client.create_collection(self.COLLECTION_NAME)

            texts = [c["text"] for c in all_chunks]
            sources = [c.get("source", "unknown") for c in all_chunks]

            self.log(f"Generating embeddings for {len(texts)} chunks…")
            embeddings = self.embedding_model.encode(texts, show_progress_bar=False).tolist()

            ids = [f"chunk_{i}" for i in range(len(texts))]
            metadatas = [{"source": src} for src in sources]

            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                metadatas=metadatas,
                documents=texts,
            )

            self.log(f"✓ Indexed {len(texts)} chunks in ChromaDB")
            return {"success": True, "indexed_chunks": len(texts)}

        except Exception as e:
            self.log(f"✗ Error indexing chunks: {e}")
            return {"success": False, "error": str(e), "indexed_chunks": 0}

    def retrieve(self, query: str, top_k: int = 5) -> Dict[str, Any]:
        """
        Retrieve relevant chunks for a query.

        Returns:
            dict with keys: retrieved_chunks (list), has_context (bool), error (str|None)
        """
        if not self.collection:
            return {
                "retrieved_chunks": [],
                "has_context": False,
                "error": "No documents indexed yet — please upload and process documents first",
            }

        if not self.embedding_model:
            return {
                "retrieved_chunks": [],
                "has_context": False,
                "error": "Embedding model not available",
            }

        try:
            # Guard: n_results cannot exceed the number of items in the collection
            collection_size = self.collection.count()
            if collection_size == 0:
                return {
                    "retrieved_chunks": [],
                    "has_context": False,
                    "error": "Collection is empty — no chunks were indexed",
                }
            n_results = min(top_k, collection_size)

            query_embedding = self.embedding_model.encode([query]).tolist()

            results = self.collection.query(
                query_embeddings=query_embedding,
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )

            retrieved_chunks = []
            if results and results.get("documents") and results["documents"][0]:
                for i, (doc, distance, meta) in enumerate(
                    zip(
                        results["documents"][0],
                        results["distances"][0],
                        results["metadatas"][0],
                    )
                ):
                    # ChromaDB returns L2 distance; convert to a 0-1 similarity score
                    similarity = max(0.0, 1.0 - distance / 2.0)
                    retrieved_chunks.append(
                        {
                            "text": doc,
                            "source": meta.get("source", "unknown"),
                            "score": round(similarity, 4),
                            "rank": i + 1,
                        }
                    )

            has_context = bool(retrieved_chunks) and retrieved_chunks[0]["score"] > 0.25

            if retrieved_chunks:
                self.log(f"✓ Retrieved {len(retrieved_chunks)} chunks (top score: {retrieved_chunks[0]['score']:.3f})")
            else:
                self.log("✓ No chunks retrieved above threshold")

            return {
                "retrieved_chunks": retrieved_chunks,
                "has_context": has_context,
                "error": None,
            }

        except Exception as e:
            self.log(f"✗ Retrieval error: {e}")
            return {"retrieved_chunks": [], "has_context": False, "error": str(e)}


    # -------------------------------------------------------------------------
    # MCP-driven pipeline helpers
    # -------------------------------------------------------------------------

    def _create_embeddings(self, message: MCPMessage):
        payload = message.payload
        result = self.index_chunks(payload.get("all_chunks", []))
        result["trace_id"] = payload.get("trace_id", message.trace_id)
        result["documents"] = len(payload.get("documents", []))

        self.send_message(
            receiver="UI",
            msg_type=MCPMessageType.INGEST_RESPONSE.value,
            payload=result,
        )

    def _retrieve_context(self, message: MCPMessage):
        payload = message.payload
        query = payload.get("query", "")
        top_k = payload.get("top_k", 5)
        trace_id = message.trace_id

        self.log(f"Retrieving context for: '{query[:70]}'")
        result = self.retrieve(query, top_k)
        result["query"] = query
        result["trace_id"] = trace_id

        self.send_message(
            receiver="LLMResponseAgent",
            msg_type=MCPMessageType.RETRIEVAL_RESULT.value,
            payload=result,
        )