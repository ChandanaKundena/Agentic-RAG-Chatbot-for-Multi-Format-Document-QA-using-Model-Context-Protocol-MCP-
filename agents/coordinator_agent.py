"""
CoordinatorAgent — Orchestrates the full RAG pipeline synchronously.

Flow:
  UI → CoordinatorAgent.ingest_documents()
         └─► IngestionAgent.process_files()
               └─► RetrievalAgent.index_chunks()

  UI → CoordinatorAgent.answer_query()
         └─► RetrievalAgent.retrieve()
               └─► LLMResponseAgent.generate()
                     └─► response dict returned to UI

MCP messages are published to the bus so the sidebar monitor captures them.
NOTE: _emit() uses STATUS_UPDATE for monitoring-only messages so it does NOT
      trigger any agent's handle_message (no agent subscribes to STATUS_UPDATE).
"""
import uuid
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Dict, Any, Optional

from agents.base_agent import BaseAgent
from agents.mcp.message_bus import MCPMessage, MCPMessageType, create_mcp_message
from agents.ingestion_agent import IngestionAgent
from agents.retrieval_agent import RetrievalAgent
from agents.llm_response_agent import LLMResponseAgent


class CoordinatorAgent(BaseAgent):
    """
    Top-level agent that orchestrates the three specialist agents.
    Runs synchronously inside the Streamlit thread — no busy-wait loops.
    """

    def __init__(self, ollama_model: Optional[str] = None):
        super().__init__("CoordinatorAgent")
        self.ingestion_agent = IngestionAgent()
        self.retrieval_agent = RetrievalAgent()
        self.llm_agent = LLMResponseAgent(ollama_model=ollama_model)
        self.log("✓ All agents initialised and subscribed to message bus")

    # -------------------------------------------------------------------------
    # MCP handler (required by BaseAgent)
    # -------------------------------------------------------------------------

    def handle_message(self, message: MCPMessage):
        """CoordinatorAgent receives COORDINATOR_COMMAND msgs from the bus"""
        if message.type == MCPMessageType.COORDINATOR_COMMAND.value:
            cmd = message.payload.get("command")
            if cmd == "ingest":
                self.ingest_documents(message.payload.get("files", []))
            elif cmd == "query":
                self.answer_query(
                    query=message.payload.get("query", ""),
                    top_k=message.payload.get("top_k", 5),
                )

    # -------------------------------------------------------------------------
    # Public pipeline methods
    # -------------------------------------------------------------------------

    def ingest_documents(self, files: List[Dict]) -> Dict[str, Any]:
        """
        Full ingestion pipeline: parse → chunk → embed → index.

        Args:
            files: list of {"filename": str, "bytes": bytes}

        Returns:
            dict with keys: success, document_count, chunk_count,
                            indexed_chunks, errors, documents
        """
        trace_id = f"ingest-{str(uuid.uuid4())[:8]}"
        self.log(f"▶ Starting ingestion pipeline (trace={trace_id}) — {len(files)} file(s)")

        all_errors: List[str] = []

        # ── Step 1: log UI → Coordinator (monitoring only) ───────────────────
        self._emit_monitor(
            sender="UI",
            receiver="CoordinatorAgent",
            msg_type=MCPMessageType.DOCUMENT_UPLOAD.value,
            payload={"file_count": len(files), "filenames": [f["filename"] for f in files]},
            trace_id=trace_id,
        )

        # ── Step 2: Coordinator → IngestionAgent (monitoring + direct call) ──
        # IMPORTANT: we use STATUS_UPDATE here (not DOCUMENT_UPLOAD) so that
        # IngestionAgent.handle_message is NOT triggered with an empty file list.
        self._emit_monitor(
            sender="CoordinatorAgent",
            receiver="IngestionAgent",
            msg_type=MCPMessageType.STATUS_UPDATE.value,
            payload={"action": "parse_files", "file_count": len(files)},
            trace_id=trace_id,
        )
        ingest_result = self.ingestion_agent.process_files(files)
        all_errors.extend(ingest_result.get("errors", []))

        self.log(
            f"  IngestionAgent: {ingest_result['document_count']} docs, "
            f"{ingest_result['chunk_count']} chunks, {len(ingest_result.get('errors',[]))} errors"
        )

        if not ingest_result.get("all_chunks"):
            msg = all_errors if all_errors else ["No text could be extracted from the uploaded files"]
            self.log(f"✗ Ingestion produced no chunks. errors={msg}")
            return {
                "success": False,
                "document_count": ingest_result.get("document_count", 0),
                "chunk_count": 0,
                "indexed_chunks": 0,
                "errors": msg,
                "documents": ingest_result.get("documents", []),
            }

        # ── Step 3: IngestionAgent → RetrievalAgent (monitoring + direct call) ─
        self._emit_monitor(
            sender="IngestionAgent",
            receiver="RetrievalAgent",
            msg_type=MCPMessageType.INGEST_RESPONSE.value,
            payload={
                "chunk_count": ingest_result["chunk_count"],
                "document_count": ingest_result["document_count"],
            },
            trace_id=trace_id,
        )
        index_result = self.retrieval_agent.index_chunks(ingest_result["all_chunks"])

        if index_result.get("error"):
            all_errors.append(f"Indexing: {index_result['error']}")

        self.log(
            f"  RetrievalAgent: indexed={index_result.get('indexed_chunks', 0)}, "
            f"success={index_result.get('success')}, error={index_result.get('error')}"
        )

        # ── Step 4: RetrievalAgent → CoordinatorAgent (monitoring) ───────────
        self._emit_monitor(
            sender="RetrievalAgent",
            receiver="CoordinatorAgent",
            msg_type=MCPMessageType.STATUS_UPDATE.value,
            payload={
                "status": "indexed" if index_result.get("success") else "failed",
                "indexed_chunks": index_result.get("indexed_chunks", 0),
            },
            trace_id=trace_id,
        )

        success = index_result.get("success", False)
        self.log(
            f"{'✓' if success else '✗'} Ingestion complete — "
            f"{ingest_result['document_count']} docs, "
            f"{index_result.get('indexed_chunks', 0)} chunks indexed"
        )

        return {
            "success": success,
            "document_count": ingest_result["document_count"],
            "chunk_count": ingest_result["chunk_count"],
            "indexed_chunks": index_result.get("indexed_chunks", 0),
            "errors": all_errors,          # includes BOTH ingestion AND indexing errors
            "documents": ingest_result.get("documents", []),
        }

    def answer_query(
        self,
        query: str,
        top_k: int = 5,
    ) -> Dict[str, Any]:
        """
        Full query pipeline: retrieve → generate.

        Args:
            query: user's question string
            top_k: number of chunks to retrieve

        Returns:
            dict with keys: response, source_type, sources, query, trace_id
        """
        trace_id = f"query-{str(uuid.uuid4())[:8]}"
        self.log(f"▶ Starting query pipeline (trace={trace_id}): '{query[:60]}'")

        # Step 1: UI → Coordinator (monitoring)
        self._emit_monitor(
            sender="UI",
            receiver="CoordinatorAgent",
            msg_type=MCPMessageType.QUERY_REQUEST.value,
            payload={"query": query, "top_k": top_k},
            trace_id=trace_id,
        )

        # Step 2: Coordinator → RetrievalAgent (monitoring + direct call)
        self._emit_monitor(
            sender="CoordinatorAgent",
            receiver="RetrievalAgent",
            msg_type=MCPMessageType.RETRIEVAL_REQUEST.value,
            payload={"query": query, "top_k": top_k},
            trace_id=trace_id,
        )
        retrieval_result = self.retrieval_agent.retrieve(query, top_k)
        self.log(
            f"  RetrievalAgent: {len(retrieval_result['retrieved_chunks'])} chunks, "
            f"has_context={retrieval_result['has_context']}"
        )

        # Step 3: RetrievalAgent → LLMResponseAgent (monitoring + direct call)
        self._emit_monitor(
            sender="RetrievalAgent",
            receiver="LLMResponseAgent",
            msg_type=MCPMessageType.RETRIEVAL_RESULT.value,
            payload={
                "query": query,
                "top_chunks": [c["text"] for c in retrieval_result["retrieved_chunks"][:3]],
                "chunk_count": len(retrieval_result["retrieved_chunks"]),
                "has_context": retrieval_result["has_context"],
            },
            trace_id=trace_id,
        )
        llm_result = self.llm_agent.generate(
            query=query,
            retrieved_chunks=retrieval_result["retrieved_chunks"],
            has_context=retrieval_result["has_context"],
            conversation_history=self.llm_agent.conversation_history,
        )

        # Step 4: LLMResponseAgent → UI (monitoring)
        self._emit_monitor(
            sender="LLMResponseAgent",
            receiver="UI",
            msg_type=MCPMessageType.LLM_RESPONSE.value,
            payload={
                "query": query,
                "response_preview": (llm_result["response"][:100] + "…")
                    if len(llm_result["response"]) > 100
                    else llm_result["response"],
                "source_type": llm_result["source_type"],
            },
            trace_id=trace_id,
        )

        llm_result["trace_id"] = trace_id
        self.log(f"✓ Query answered (source: {llm_result['source_type']})")
        return llm_result

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _emit_monitor(
        self,
        sender: str,
        receiver: str,
        msg_type: str,
        payload: Dict,
        trace_id: str,
    ):
        """
        Publish a MCP message purely for monitoring/tracing purposes.
        Uses STATUS_UPDATE type for agent-addressed monitoring messages so
        that no agent's handle_message accidentally triggers on it.
        """
        msg = create_mcp_message(
            sender=sender,
            receiver=receiver,
            msg_type=msg_type,
            payload=payload,
            trace_id=trace_id,
        )
        self.message_bus.publish(msg)
