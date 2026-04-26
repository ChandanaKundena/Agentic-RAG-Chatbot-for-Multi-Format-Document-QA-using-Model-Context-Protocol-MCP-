# Agentic RAG Chatbot with Model Context Protocol (MCP)

A production-ready agent-based Retrieval-Augmented Generation (RAG) chatbot that answers questions from uploaded documents (PDF, PPTX, CSV, DOCX, TXT, MD) with Wikipedia fallback.

## 🏗️ Architecture

- **3 Agent System** with MCP communication:
  - `IngestionAgent`: Parses & preprocesses documents
  - `RetrievalAgent`: Handles embeddings + semantic search
  - `LLMResponseAgent`: Generates responses with Wikipedia fallback

- **MCP (Model Context Protocol)**: Structured JSON message passing between agents
- **Vector Store**: ChromaDB with Sentence Transformers (all-MiniLM-L6-v2)
- **Fallback**: Wikipedia API for queries not found in documents

## 🚀 Quick Start

### 1. Clone & Install
```bash
git clone https://github.com/yourusername/agentic-rag-chatbot
cd agentic-rag-chatbot
pip install -r requirements.txt"# Agentic-RAG-Chatbot-for-Multi-Format-Document-QA-using-Model-Context-Protocol-MCP-" 
