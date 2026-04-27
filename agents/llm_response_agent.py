"""LLM Response Agent — Generates answers using Ollama + Wikipedia fallback"""
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Dict, Any, List, Optional

from agents.base_agent import BaseAgent
from agents.mcp.message_bus import MCPMessage, MCPMessageType
from agents.mcp.utils.wikipedia_fallback import WikipediaSearch


class LLMResponseAgent(BaseAgent):
    """
    Generates final responses using:
      1. Ollama (local LLM) + retrieved document context
      2. Wikipedia fallback if no relevant chunks found
      3. Graceful default if both fail
    """

    DEFAULT_MODEL = "llama3.2"   # change to any model you have pulled in Ollama
    OLLAMA_HOST = "http://localhost:11434"

    def __init__(self, ollama_model: Optional[str] = None):
        super().__init__("LLMResponseAgent")
        self.ollama_model = ollama_model or os.getenv("OLLAMA_MODEL", self.DEFAULT_MODEL)
        self.wikipedia = WikipediaSearch()
        self.conversation_history: List[Dict[str, Any]] = []
        self._check_ollama()

    # -------------------------------------------------------------------------
    # Ollama availability check
    # -------------------------------------------------------------------------

    def _check_ollama(self):
        try:
            import ollama
            models = ollama.list()
            available = [m["model"] for m in models.get("models", [])]
            if not available:
                self.log("⚠ Ollama is running but no models are pulled yet.")
            elif self.ollama_model not in available:
                # Use first available model as fallback
                first = available[0]
                self.log(
                    f"⚠ Model '{self.ollama_model}' not found. "
                    f"Available: {available}. Using '{first}'."
                )
                self.ollama_model = first
            else:
                self.log(f"✓ Ollama ready — model: {self.ollama_model}")
        except Exception as e:
            self.log(f"⚠ Could not connect to Ollama: {e}  (will use template fallback)")

    # -------------------------------------------------------------------------
    # MCP message handler
    # -------------------------------------------------------------------------

    def handle_message(self, message: MCPMessage):
        if message.type == MCPMessageType.RETRIEVAL_RESULT.value:
            self._generate_response(message)
        elif message.type == MCPMessageType.ERROR.value:
            self._handle_error(message)

    # -------------------------------------------------------------------------
    # Public synchronous API (used by CoordinatorAgent)
    # -------------------------------------------------------------------------

    def generate(
        self,
        query: str,
        retrieved_chunks: List[Dict],
        has_context: bool,
        conversation_history: Optional[List] = None,
    ) -> Dict[str, Any]:
        """
        Generate a response for `query` given the retrieved context.

        Returns dict with keys:
            response (str), source_type (str), sources (list), query (str)
        """
        response_text = ""
        sources_used: List[Dict] = []
        source_type = "none"

        if has_context and retrieved_chunks:
            self.log(f"🧠 Querying Ollama with {len(retrieved_chunks)} context chunks…")
            response_text = self._call_ollama(
                query, retrieved_chunks, conversation_history or []
            )
            sources_used = [
                {
                    "source_file": c.get("source", "Unknown"),
                    "excerpt": c.get("text", "")[:250],
                    "score": c.get("score", 0.0),
                    "rank": c.get("rank", i + 1),
                }
                for i, c in enumerate(retrieved_chunks[:4])
            ]
            source_type = "documents"

        else:
            self.log("No relevant document context — trying Wikipedia fallback…")
            wiki = self.wikipedia.search(query)
            if wiki.get("success"):
                # Feed the Wikipedia extract through Ollama for a better answer
                wiki_chunk = [{"text": wiki["content"], "source": "Wikipedia"}]
                response_text = self._call_ollama(query, wiki_chunk, [])
                if not response_text:
                    response_text = wiki["content"]
                sources_used = [
                    {
                        "source_file": "Wikipedia",
                        "title": wiki.get("title", ""),
                        "url": wiki.get("url", ""),
                        "excerpt": wiki.get("content", "")[:250],
                    }
                ]
                source_type = "wikipedia"
                self.log(f"✓ Wikipedia: {wiki.get('title')}")
            else:
                response_text = self._default_response(query)
                source_type = "fallback"
                self.log("⚠ Using default fallback response")

        # Store in conversation history (keep last 20 turns)
        entry = {
            "query": query,
            "response": response_text,
            "sources": sources_used,
            "source_type": source_type,
        }
        self.conversation_history.append(entry)
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]

        return {
            "query": query,
            "response": response_text,
            "sources": sources_used,
            "source_type": source_type,
        }

    # -------------------------------------------------------------------------
    # Ollama inference
    # -------------------------------------------------------------------------

    def _call_ollama(
        self,
        query: str,
        chunks: List[Dict],
        history: List[Dict],
    ) -> str:
        """Call Ollama with a RAG prompt and return the generated text."""
        try:
            import ollama

            context_text = "\n\n".join(
                f"[Source: {c.get('source', 'unknown')}]\n{c.get('text', '')}"
                for c in chunks
            )

            # Build conversation messages
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are an expert document analysis assistant. "
                        "Answer the user's question using ONLY the provided context. "
                        "Be concise, clear, and cite sources when possible. "
                        "If the context doesn't fully answer the question, say so honestly."
                    ),
                }
            ]

            # Include last 3 conversation turns for multi-turn support
            for turn in history[-3:]:
                messages.append({"role": "user", "content": turn.get("query", "")})
                messages.append({"role": "assistant", "content": turn.get("response", "")})

            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Context from documents:\n\n{context_text}\n\n"
                        f"Question: {query}"
                    ),
                }
            )

            response = ollama.chat(
                model=self.ollama_model,
                messages=messages,
                options={"temperature": 0.2, "num_predict": 512},
            )

            return response["message"]["content"].strip()

        except ImportError:
            self.log("✗ ollama package not installed — using template fallback")
            return self._template_answer(query, chunks)
        except Exception as e:
            self.log(f"✗ Ollama error: {e} — using template fallback")
            return self._template_answer(query, chunks)

    def _template_answer(self, query: str, chunks: List[Dict]) -> str:
        """Simple template-based answer when Ollama is unavailable"""
        if not chunks:
            return self._default_response(query)
        best = chunks[0]
        score = best.get("score", 0)
        text = best.get("text", "")[:600]
        source = best.get("source", "your document")
        prefix = (
            f"**Based on {source}:**\n\n"
            if score > 0.5
            else f"**Partially relevant content from {source}:**\n\n"
        )
        return prefix + text

    def _default_response(self, query: str) -> str:
        return (
            f"I couldn't find relevant information about **'{query}'** "
            "in your uploaded documents or Wikipedia.\n\n"
            "**Suggestions:**\n"
            "- Upload documents that cover this topic\n"
            "- Try rephrasing your question\n"
            "- Ask about specific concepts mentioned in your documents"
        )

    # -------------------------------------------------------------------------
    # MCP-driven pipeline
    # -------------------------------------------------------------------------

    def _generate_response(self, message: MCPMessage):
        payload = message.payload
        result = self.generate(
            query=payload.get("query", ""),
            retrieved_chunks=payload.get("retrieved_chunks", []),
            has_context=payload.get("has_context", False),
            conversation_history=self.conversation_history,
        )
        result["trace_id"] = payload.get("trace_id", message.trace_id)

        self.send_message(
            receiver="UI",
            msg_type=MCPMessageType.LLM_RESPONSE.value,
            payload=result,
        )

    def _handle_error(self, message: MCPMessage):
        error = message.payload.get("error", "Unknown error")
        self.log(f"✗ Received error: {error}")
        self.send_message(
            receiver="UI",
            msg_type=MCPMessageType.ERROR.value,
            payload={
                "trace_id": message.payload.get("trace_id", message.trace_id),
                "error": error,
            },
        )