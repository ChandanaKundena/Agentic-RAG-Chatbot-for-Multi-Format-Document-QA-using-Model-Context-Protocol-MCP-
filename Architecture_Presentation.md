# Agentic RAG Chatbot with MCP — Architecture Presentation

---

## Slide 1 — Title

# 🤖 Agentic RAG Chatbot
### with Model Context Protocol (MCP)

**Multi-Format Document Q&A using Local LLM**

| | |
|---|---|
| **Author** | Kundena Chandana |
| **LLM** | Ollama (llama3.2 — local, no API key) |
| **Stack** | Python · Streamlit · ChromaDB · SentenceTransformers |
| **Agents** | CoordinatorAgent · IngestionAgent · RetrievalAgent · LLMResponseAgent |

---

## Slide 2 — Agent-Based Architecture with MCP Integration

### System Architecture

```
╔══════════════════════════════════════════════════════════════════╗
║                      Streamlit UI Layer                          ║
║   [Upload Docs]    [Chat Input]    [MCP Trace Viewer]           ║
╚══════════════════════════════╦═══════════════════════════════════╝
                               │  MCP: COORDINATOR_COMMAND
                               ▼
              ╔════════════════════════════╗
              ║     CoordinatorAgent       ║  ← NEW orchestration layer
              ║   (Synchronous Pipeline)   ║
              ╚═════════╦══════╦═══════════╝
                        │      │
        DOCUMENT_UPLOAD │      │ RETRIEVAL_REQUEST
                        ▼      ▼
          ╔─────────────────╗  ╔──────────────────╗
          │  IngestionAgent │  │  RetrievalAgent  │
          │                 │  │                  │
          │ • PyMuPDF (PDF) │  │ • SentenceTransf │
          │ • python-docx   │  │ • ChromaDB       │
          │ • python-pptx   │  │ • Cosine search  │
          │ • pandas (CSV)  │  │ • Top-K chunks   │
          │ • Chunking 800w │  │                  │
          ╚────────┬────────╝  ╚────────┬─────────╝
     INGEST_RESPONSE│              RETRIEVAL_RESULT│
                    │                              │
                    └──────────────┬───────────────┘
                                   ▼
                    ╔──────────────────────────────╗
                    │      LLMResponseAgent        │
                    │                              │
                    │ • Ollama (llama3.2)          │
                    │ • Multi-turn conversation    │
                    │ • Wikipedia fallback         │
                    │ • Template fallback          │
                    ╚──────────────┬───────────────╝
                               LLM_RESPONSE
                                   │
                                   ▼
                            [ Answer to UI ]
```

### MCP Message Types Used

| Message Type | From → To | Purpose |
|---|---|---|
| `COORDINATOR_COMMAND` | UI → Coordinator | Trigger pipeline |
| `DOCUMENT_UPLOAD` | Coordinator → Ingestion | Start parsing |
| `INGEST_RESPONSE` | Ingestion → Retrieval | Pass chunks |
| `RETRIEVAL_REQUEST` | Coordinator → Retrieval | Search query |
| `RETRIEVAL_RESULT` | Retrieval → LLM | Pass top chunks |
| `LLM_RESPONSE` | LLM → UI | Final answer |
| `STATUS_UPDATE` | Retrieval → Coordinator | Indexing done |
| `ERROR` | Any → Any | Error propagation |

---

## Slide 3 — System Flow Diagram (Message Passing)

### Document Ingestion Flow

```
User uploads: sales_review.pdf, metrics.csv
         │
         ▼
UI reads file bytes → sends to CoordinatorAgent
         │
         ├── MCP ──► IngestionAgent
         │           ├─ PyMuPDF → parse PDF → 18 pages
         │           ├─ pandas  → parse CSV → 200 rows
         │           └─ chunk_text (800 words, 150 overlap) → 42 chunks
         │
         ├── MCP (INGEST_RESPONSE) ──► RetrievalAgent
         │           ├─ SentenceTransformer encodes 42 chunks
         │           └─ ChromaDB indexes embeddings
         │
         └── MCP (STATUS_UPDATE) ──► CoordinatorAgent
                     └─ UI shows "42 chunks indexed ✓"
```

### Query Flow

```
User asks: "What KPIs were tracked in Q1?"
         │
         ▼
CoordinatorAgent
         │
         ├── MCP (RETRIEVAL_REQUEST) ──► RetrievalAgent
         │           ├─ Encode query → embedding vector
         │           ├─ ChromaDB cosine search → top-5 chunks
         │           └─ Score threshold: > 0.25 = has_context
         │
         ├── MCP (RETRIEVAL_RESULT) ──► LLMResponseAgent
         │           ├─ Build RAG prompt with context chunks
         │           ├─ Call Ollama (llama3.2) → stream response
         │           └─ Fallback: Wikipedia → template
         │
         └── MCP (LLM_RESPONSE) ──► UI
                     └─ Display answer + source chunks + score
```

---

## Slide 4 — Tech Stack

### Technology Choices

| Component | Technology | Why |
|---|---|---|
| **UI Framework** | Streamlit 1.32 | Rapid Python web apps, great for ML |
| **LLM** | Ollama (llama3.2) | Local inference, no API cost, privacy |
| **Embeddings** | sentence-transformers `all-MiniLM-L6-v2` | Fast, accurate, 384-dims, free |
| **Vector DB** | ChromaDB 0.4.22 | Simple, embedded, no server needed |
| **PDF Parser** | PyMuPDF (fitz) | Best text accuracy, handles scanned+digital |
| **DOCX Parser** | python-docx | Official OOXML support |
| **PPTX Parser** | python-pptx | Slide shape text extraction |
| **CSV/Excel** | pandas + openpyxl | Tabular data to text |
| **MCP Bus** | Custom in-memory pub/sub | Zero-dependency, synchronous, traceable |
| **Auth** | SQLite + SHA-256 | Simple user management |
| **Fallback** | Wikipedia REST API | Covers out-of-document queries |

### Architecture Patterns

- **Publisher-Subscriber**: `MCPMessageBus` routes messages by receiver name
- **Synchronous Pipeline**: `CoordinatorAgent` drives agents in sequence (solves Streamlit's threading constraint)
- **Chain of Responsibility**: Each agent handles its message type only
- **Strategy Pattern**: LLM fallback chain (Ollama → Wikipedia → Template)

---

## Slide 5 — UI Screenshots

### Login Page
- Dark glassmorphism design
- Login / Register tabs
- Supported format badges (PDF, CSV, DOCX, PPTX, TXT)

### Main Chatbot Page
- **Left panel**: Document uploader + indexed doc list (type badge, chunk count)
- **Right panel**: Multi-turn chat with agent bubbles
- **Top row**: Live metrics (docs, chunks, queries, status)
- **Sidebar**: Live MCP message trace, agent architecture diagram

### Key UI Features
- ✅ Pipeline step animations during processing
- ✅ Source chunk expandable with similarity scores
- ✅ Wikipedia source links
- ✅ Response time display per answer
- ✅ Trace ID shown per message
- ✅ MCP JSON example visible in UI

---

## Slide 6 — Challenges Faced & Future Scope

### Challenges Faced

| # | Challenge | Solution |
|---|---|---|
| 1 | **Streamlit single-thread deadlock** — MCP callbacks never fired in busy-wait loop | Added `CoordinatorAgent` with synchronous pipeline; no threading needed |
| 2 | **ChromaDB reset API** — `collection.delete(where={})` is invalid | Used `delete_collection()` + `create_collection()` for clean resets |
| 3 | **File object mismatch** — UI sent `UploadedFile` objects but IngestionAgent expected dicts | Standardised on `{filename, bytes}` dicts; UI reads bytes before sending |
| 4 | **Duplicate `chunk_text`** method — only second definition executed | Removed duplicate; single word-overlap implementation |
| 5 | **Dead code in retrieval** — code after `return` never ran (second ChromaDB query block) | Cleaned up; single query path with proper similarity scoring |
| 6 | **Stray methods in wrong class** — parser methods in `WikipediaSearch` | Moved all parsing to `FileParser`; cleaned `WikipediaSearch` |
| 7 | **Wrong import path** — `from mcp.message_bus import ...` (system mcp) | Fixed to `from agents.mcp.message_bus import ...` |

### Future Scope

- 🔮 **Persistent ChromaDB** — survive app restarts; namespaced per user
- 🔮 **Streaming responses** — token-by-token display from Ollama
- 🔮 **Document re-ranking** — cross-encoder for higher precision
- 🔮 **Multi-modal** — image extraction from PDFs, PowerPoint diagrams
- 🔮 **OpenAI/Anthropic option** — pluggable LLM backend via strategy pattern
- 🔮 **REST API** — expose agents as FastAPI endpoints for external integrations
- 🔮 **Async MCP** — Redis pub/sub for distributed multi-agent systems
- 🔮 **Export** — download conversation as PDF or markdown report
