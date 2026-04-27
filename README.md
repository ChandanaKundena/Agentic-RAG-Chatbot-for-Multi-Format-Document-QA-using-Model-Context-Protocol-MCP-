# 🤖 Agentic RAG Chatbot with Model Context Protocol (MCP)

> Multi-format Document Q&A powered by **Ollama** (local LLM) · **ChromaDB** · **Streamlit**

---

## 📌 Overview

This project implements an **agentic Retrieval-Augmented Generation (RAG)** chatbot that:

- Parses **PDF, PPTX, CSV, DOCX, TXT, MD, XLSX** documents
- Uses **4 specialised agents** communicating via **MCP (Model Context Protocol)**
- Performs **semantic search** with SentenceTransformers + ChromaDB
- Generates **AI answers** using a local Ollama LLM (no API key needed)
- Falls back to **Wikipedia** when documents don't contain the answer
- Provides a **premium dark-mode Streamlit UI** with live MCP message tracing

---

## 🏛️ Agent Architecture

```
User (Streamlit UI)
        │
        ▼  COORDINATOR_COMMAND / QUERY_REQUEST (MCP)
┌────────────────────┐
│  CoordinatorAgent  │  ← orchestrates the full pipeline
└────────────────────┘
    │           │
    │ DOCUMENT_UPLOAD   RETRIEVAL_REQUEST
    ▼           ▼
┌──────────────┐  ┌─────────────────┐  ┌───────────────────┐
│IngestionAgent│  │ RetrievalAgent  │  │ LLMResponseAgent  │
│  parse+chunk │→ │ embed+ChromaDB  │→ │ Ollama + Wikipedia│
└──────────────┘  └─────────────────┘  └───────────────────┘
   INGEST_RESPONSE   RETRIEVAL_RESULT      LLM_RESPONSE
```

### MCP Message Example

```json
{
  "type": "RETRIEVAL_RESULT",
  "sender": "RetrievalAgent",
  "receiver": "LLMResponseAgent",
  "trace_id": "query-a3f9b2c1",
  "payload": {
    "top_chunks": ["slide 3: revenue up 18%", "doc: Q1 KPI summary..."],
    "query": "What KPIs were tracked in Q1?",
    "has_context": true
  }
}
```

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **UI** | Streamlit + custom CSS (glassmorphism) |
| **LLM** | Ollama (llama3.2 / any local model) |
| **Embeddings** | `sentence-transformers` (all-MiniLM-L6-v2) |
| **Vector DB** | ChromaDB (ephemeral, in-memory) |
| **PDF** | PyMuPDF (fitz) |
| **DOCX** | python-docx |
| **PPTX** | python-pptx |
| **CSV/XLSX** | pandas + openpyxl |
| **Fallback** | Wikipedia REST API |
| **Auth** | SQLite (bcrypt-style SHA-256) |
| **MCP Bus** | Custom in-memory pub/sub |

---

## ⚡ Quick Start

### Prerequisites

- Python 3.9+
- [Ollama](https://ollama.com) installed and running

### 1. Clone & Install

```bash
git clone <your-repo-url>
cd "Rag project"

# Create virtual environment (recommended)
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
```

### 2. Pull an Ollama Model

```bash
ollama pull llama3.2        # recommended (~2 GB)
# or
ollama pull mistral
ollama pull phi3
```

### 3. (Optional) Change the Default Model

Edit `agents/llm_response_agent.py` line:
```python
DEFAULT_MODEL = "llama3.2"   # ← change to your model
```

Or set an environment variable:
```bash
set OLLAMA_MODEL=mistral     # Windows
export OLLAMA_MODEL=mistral  # macOS/Linux
```

### 4. Run the App

```bash
streamlit run app.py
```

Open **http://localhost:8501** in your browser.

---

## 📁 Project Structure

```
Rag project/
├── app.py                          # Streamlit UI (entry point)
├── requirements.txt
├── users.db                        # SQLite user auth (auto-created)
├── Architecture_Presentation.md    # Slide deck (Markdown)
│
└── agents/
    ├── __init__.py
    ├── base_agent.py               # Abstract base with MCP send/receive
    ├── coordinator_agent.py        # 🎯 Orchestrates all agents
    ├── ingestion_agent.py          # 📄 Parses & chunks documents
    ├── retrieval_agent.py          # 🔍 Embeds & retrieves via ChromaDB
    ├── llm_response_agent.py       # 🧠 Ollama + Wikipedia answer gen
    └── mcp/
        ├── __init__.py
        ├── message_bus.py          # In-memory MCP pub/sub bus
        └── utils/
            ├── __init__.py
            ├── file_parser.py      # Multi-format document parser
            └── wikipedia_fallback.py
```

---

## 🔄 Sample Workflow

```
User uploads: sales_review.pdf, metrics.csv
User asks:    "What KPIs were tracked in Q1?"

➡  UI → CoordinatorAgent   (COORDINATOR_COMMAND)
➡  CoordinatorAgent → IngestionAgent   (DOCUMENT_UPLOAD)
      IngestionAgent parses PDFs, CSVs → 42 chunks
➡  IngestionAgent → RetrievalAgent   (INGEST_RESPONSE)
      RetrievalAgent embeds & indexes in ChromaDB
➡  CoordinatorAgent → RetrievalAgent   (RETRIEVAL_REQUEST)
      RetrievalAgent finds top-5 relevant chunks
➡  RetrievalAgent → LLMResponseAgent   (RETRIEVAL_RESULT)
      LLMResponseAgent calls Ollama with context
➡  LLMResponseAgent → UI   (LLM_RESPONSE)
      "In Q1, the tracked KPIs included Revenue Growth (+18%),
       Customer Retention Rate (94%), and NPS Score (72)..."
```

---

## 🧪 Supported File Formats

| Format | Parser | Notes |
|---|---|---|
| `.pdf` | PyMuPDF | Page-level text extraction |
| `.docx` | python-docx | Paragraph extraction |
| `.pptx` | python-pptx | Per-slide text shapes |
| `.csv` | csv stdlib | Comma-separated rows |
| `.xlsx` / `.xls` | pandas | DataFrame → string |
| `.txt` / `.md` | Built-in decode | UTF-8 |

---

## ❓ Troubleshooting

| Issue | Fix |
|---|---|
| `ollama.ResponseError: model not found` | Run `ollama pull llama3.2` |
| `chromadb` import error | `pip install chromadb==0.4.22` |
| `sentence_transformers` slow first run | Model downloads on first use (~90 MB) |
| Empty answers | Upload documents first, then ask questions |
| Port 8501 busy | `streamlit run app.py --server.port 8502` |

---

## 📊 Architecture Presentation

See [`Architecture_Presentation.md`](./Architecture_Presentation.md) for the full slide deck.

---

## 🔮 Future Improvements

- [ ] Persistent ChromaDB (disk-based) across sessions
- [ ] Multi-user document namespacing
- [ ] OpenAI / Anthropic API option alongside Ollama
- [ ] Streaming LLM responses (token-level)
- [ ] Document re-ranking with cross-encoders
- [ ] Export chat as PDF report
