"""
TECHNICAL DOCUMENTATION: Agentic RAG Chatbot with MCP

This document provides comprehensive technical details about the system architecture,
implementation details, and extension points for developers.
"""

# ============================================================================
# 1. SYSTEM ARCHITECTURE
# ============================================================================

"""
The system follows a modular agentic architecture with MCP-based communication.

┌─────────────────────────────────────────────────────────────────────────┐
│                           STREAMLIT UI LAYER                            │
│  - User Authentication (SQLite)                                         │
│  - Document Upload Manager                                              │
│  - Chat Interface                                                        │
└─────────────────┬───────────────────────────────────────────────────────┘
                  │ MCP Messages
                  │
┌─────────────────▼───────────────────────────────────────────────────────┐
│                    MCP MESSAGE BUS (message_bus.py)                      │
│  - Publish/Subscribe mechanism                                           │
│  - Message history tracking                                              │
│  - Result storage and retrieval                                          │
└─────────────────┬───────────────────────────────────────────────────────┘
                  │
     ┌────────────┼────────────┐
     │            │            │
     ▼            ▼            ▼
┌──────────────┐ ┌────────────────┐ ┌──────────────────┐
│ Ingestion    │ │ Retrieval      │ │ LLM Response     │
│ Agent        │ │ Agent          │ │ Agent            │
├──────────────┤ ├────────────────┤ ├──────────────────┤
│ • Parse      │ │ • Embed chunks │ │ • Generate       │
│ • Chunk      │ │ • Store in DB  │ │   answers        │
│ • Metadata   │ │ • Search       │ │ • Fallback       │
│ • Validate   │ │ • Score        │ │ • History        │
└──────────────┘ └────────────────┘ └──────────────────┘
      │                 │                     │
      └─────────────────┴─────────────────────┘
                 │
      ┌──────────┼──────────────┬────────────────┐
      │          │              │                │
      ▼          ▼              ▼                ▼
   FileParser ChromaDB  SentenceTransformer WikipediaAPI


# ============================================================================
# 2. MESSAGE FLOW DETAILED
# ============================================================================

## Document Ingestion Flow

Step 1: User uploads document via UI
  └─→ app.process_document(uploaded_file)
      └─→ Read file bytes
      └─→ Create DOCUMENT_UPLOAD message
      └─→ Publish to MessageBus
      
Step 2: IngestionAgent receives DOCUMENT_UPLOAD
  └─→ IngestionAgent.handle_message()
      └─→ For each file:
          ├─→ FileParser.parse_file(bytes, extension)
          │   ├─→ PDF: PyMuPDF → extract text → per-page items
          │   ├─→ PPTX: python-pptx → extract text → per-slide items
          │   ├─→ CSV: csv module → parse rows
          │   ├─→ DOCX: python-docx → extract paragraphs
          │   ├─→ TXT/MD: decode bytes
          │   └─→ Return: full_text
          │
          ├─→ FileParser.chunk_text(full_text)
          │   ├─→ Split into sentences
          │   ├─→ Group into 500-word chunks
          │   ├─→ Add 100-word overlap between chunks
          │   └─→ Return: List[chunk_texts]
          │
          └─→ Create metadata dict
              ├─→ filename
              ├─→ file_type
              ├─→ total_characters
              ├─→ chunk_count
              └─→ chunks: List[str]

Step 3: IngestionAgent sends INGEST_RESPONSE
  └─→ Publish message to RetrievalAgent with:
      ├─→ all_chunks: List[Dict] with text and source
      ├─→ documents: List[metadata]
      ├─→ chunk_count: int
      └─→ document_count: int

Step 4: RetrievalAgent receives INGEST_RESPONSE
  └─→ RetrievalAgent.handle_message()
      └─→ _create_embeddings(payload)
          ├─→ Extract chunk texts
          ├─→ SentenceTransformer.encode(texts)
          │   └─→ Converts text → 384-dim vectors
          ├─→ ChromaDB.add(ids, embeddings, docs, metadatas)
          │   └─→ Store in collection "rag_documents"
          └─→ Publish confirmation to UI


## Query Processing Flow

Step 1: User asks question
  └─→ app.process_query(query_text)
      └─→ Create RETRIEVAL_REQUEST message
      └─→ Publish to MessageBus

Step 2: RetrievalAgent receives RETRIEVAL_REQUEST
  └─→ _retrieve_context(payload)
      ├─→ Get query from payload
      ├─→ SentenceTransformer.encode([query])
      │   └─→ Convert query to 384-dim vector
      ├─→ ChromaDB.query(query_texts, n_results=5)
      │   ├─→ Compute cosine similarity
      │   ├─→ Return top-k results
      │   └─→ Score = 1 - distance
      ├─→ Format retrieved_chunks with:
      │   ├─→ text: chunk content
      │   ├─→ source: filename
      │   ├─→ score: similarity (0-1)
      │   └─→ rank: position in results
      └─→ Publish RETRIEVAL_RESULT to LLMResponseAgent

Step 3: LLMResponseAgent receives RETRIEVAL_RESULT
  └─→ _generate_response(message)
      ├─→ Check if has_context (top score > 0.3)
      │
      ├─→ IF has_context:
      │   └─→ _generate_answer_from_context()
      │       ├─→ Use best_chunk with highest score
      │       ├─→ Format answer based on confidence
      │       ├─→ Include excerpt preview
      │       └─→ Add "Found in document" note
      │
      ├─→ ELSE:
      │   └─→ wikipedia.search(query)
      │       ├─→ Clean query (remove prefixes)
      │       ├─→ API call to en.wikipedia.org
      │       ├─→ Extract page content
      │       └─→ Return Wikipedia article
      │
      └─→ Publish LLM_RESPONSE to UI with:
          ├─→ response: final answer
          ├─→ sources: List[source_dict]
          ├─→ source_type: "documents"|"wikipedia"|"fallback"
          └─→ has_context: bool


# ============================================================================
# 3. DATA STRUCTURES
# ============================================================================

## MCPMessage

{
  "type": "DOCUMENT_UPLOAD" | "INGEST_RESPONSE" | "RETRIEVAL_REQUEST" | "RETRIEVAL_RESULT" | "LLM_RESPONSE" | "ERROR",
  "sender": "IngestionAgent" | "RetrievalAgent" | "LLMResponseAgent" | "UI",
  "receiver": "IngestionAgent" | "RetrievalAgent" | "LLMResponseAgent" | "UI",
  "trace_id": "unique-identifier-for-tracking",
  "payload": {...},  # Message-specific data
  "timestamp": "ISO-8601 datetime"
}

## DOCUMENT_UPLOAD Payload

{
  "files": [
    {
      "file_obj": bytes,  # File content
      "filename": "document.pdf",
      "file_type": "pdf"
    }
  ]
}

## INGEST_RESPONSE Payload

{
  "trace_id": "trace-id-for-tracking",
  "documents": [
    {
      "filename": "document.pdf",
      "file_type": "pdf",
      "total_characters": 50000,
      "chunk_count": 25,
      "chunks": ["chunk1", "chunk2", ...]
    }
  ],
  "all_chunks": [
    {
      "text": "chunk content here",
      "source": "document.pdf"
    }
  ],
  "chunk_count": 25,
  "document_count": 1,
  "errors": []
}

## RETRIEVAL_REQUEST Payload

{
  "query": "What are the KPIs?",
  "top_k": 5,  # Number of results to retrieve
  "trace_id": "trace-id-for-tracking"
}

## RETRIEVAL_RESULT Payload

{
  "trace_id": "trace-id",
  "query": "What are the KPIs?",
  "retrieved_chunks": [
    {
      "text": "KPI content excerpt",
      "source": "document.pdf",
      "score": 0.95,  # Similarity score (0-1)
      "rank": 1
    }
  ],
  "has_context": true,
  "chunk_count": 3
}

## LLM_RESPONSE Payload

{
  "trace_id": "trace-id",
  "query": "What are the KPIs?",
  "response": "Based on the documents, the KPIs include...",
  "sources": [
    {
      "source_file": "document.pdf",
      "excerpt": "KPI excerpt...",
      "score": 0.95
    }
  ],
  "source_type": "documents",  # or "wikipedia" or "fallback"
  "has_context": true
}


# ============================================================================
# 4. AGENT INTERFACES
# ============================================================================

## BaseAgent (Abstract)

class BaseAgent:
    def __init__(self, name: str)
    def handle_message(self, message: MCPMessage) -> None
    def send_message(self, receiver: str, msg_type: str, payload: dict) -> str
    def log(self, message: str) -> None

## IngestionAgent

class IngestionAgent(BaseAgent):
    def __init__(self)
    def handle_message(self, message: MCPMessage)
    def _process_documents(self, message: MCPMessage)

    # Handles: DOCUMENT_UPLOAD
    # Sends: INGEST_RESPONSE to RetrievalAgent
    # Sends: ERROR to UI (on failure)

## RetrievalAgent

class RetrievalAgent(BaseAgent):
    def __init__(self)
    def handle_message(self, message: MCPMessage)
    def _create_embeddings(self, message: MCPMessage)
    def _retrieve_context(self, message: MCPMessage)

    # Handles: INGEST_RESPONSE, RETRIEVAL_REQUEST
    # Sends: INGEST_RESPONSE confirmation to UI
    # Sends: RETRIEVAL_RESULT to LLMResponseAgent
    # Sends: ERROR to UI (on failure)

## LLMResponseAgent

class LLMResponseAgent(BaseAgent):
    def __init__(self)
    def handle_message(self, message: MCPMessage)
    def _generate_response(self, message: MCPMessage)
    def _generate_answer_from_context(self, query: str, chunks: List[Dict]) -> str
    def _generate_default_response(self, query: str) -> str
    def _handle_error(self, message: MCPMessage)

    # Handles: RETRIEVAL_RESULT, ERROR
    # Sends: LLM_RESPONSE to UI
    # Sends: ERROR to UI (on failure)


# ============================================================================
# 5. EXTENSION POINTS
# ============================================================================

## Adding a New Agent

1. Create new agent class extending BaseAgent
2. Implement handle_message() method
3. Register in __init__.py
4. Update app.py to initialize agent
5. Update message bus to route messages

Example:
    class SummarizationAgent(BaseAgent):
        def __init__(self):
            super().__init__("SummarizationAgent")
        
        def handle_message(self, message: MCPMessage):
            if message.type == MCPMessageType.SUMMARIZATION_REQUEST.value:
                self._summarize(message)
        
        def _summarize(self, message: MCPMessage):
            # Implementation
            pass

## Adding New Document Format

1. Add parsing method to FileParser._parse_<format>()
2. Add extension handling in parse_file()
3. Add to supported types in UI file uploader
4. Test with sample files

Example (for JSON):
    def _parse_json(self, file) -> str:
        if isinstance(file, bytes):
            content = json.loads(file.decode('utf-8'))
        else:
            content = json.load(file)
        return json.dumps(content, indent=2)

## Adding LLM Integration

1. Add LLM initialization in LLMResponseAgent.__init__()
2. Create _call_llm() method
3. Update _generate_answer_from_context() to use LLM
4. Add error handling for API calls

Example (OpenAI):
    from openai import OpenAI
    
    def __init__(self):
        super().__init__("LLMResponseAgent")
        self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    def _call_llm(self, prompt: str) -> str:
        response = self.client.chat.completions.create(
            model="gpt-4",
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content

## Persistent Vector Store

Current: ChromaDB in-memory
Upgrade to: PostgreSQL + pgvector

1. Replace ChromaDB initialization
2. Implement connection pooling
3. Update embedding storage
4. Add persistence across sessions

Example:
    import psycopg2
    from pgvector.psycopg2 import register_vector
    
    conn = psycopg2.connect("dbname=rag user=postgres")
    register_vector(conn)
    # Use pgvector for storage


# ============================================================================
# 6. PERFORMANCE OPTIMIZATION
# ============================================================================

## Current Bottlenecks

1. Embedding Generation: ~100ms per document
   Solution: Batch processing, caching

2. Vector Search: Linear scan for small datasets
   Solution: HNSW or IVF indices (ChromaDB supports)

3. Wikipedia Fallback: Network latency
   Solution: Cache Wikipedia queries

4. UI Refresh: Full page reload after chat
   Solution: WebSocket for incremental updates

## Optimization Strategies

1. Batch Embeddings
   - Group chunks by 100
   - Generate embeddings in parallel
   - Use GPU if available

2. Caching
   - Cache embedding results
   - Cache Wikipedia responses
   - Cache frequently asked questions

3. Indexing
   - Enable ChromaDB indexing
   - Use metadata filters
   - Pre-compute common embeddings

4. Lazy Loading
   - Load agents on demand
   - Stream responses
   - Progressive document processing


# ============================================================================
# 7. DEBUGGING AND MONITORING
# ============================================================================

## Message Bus Debug

    # View all messages
    message_bus.get_history()
    
    # View messages for specific agent
    message_bus.get_history("RetrievalAgent")
    
    # View results
    message_bus.results[trace_id]

## Agent Logging

Each agent logs with prefix [AgentName]:
    [IngestionAgent] Processing 1 documents
    [RetrievalAgent] Creating embeddings for 25 chunks
    [LLMResponseAgent] Generated response from context

Enable debug logging:
    import logging
    logging.basicConfig(level=logging.DEBUG)

## Performance Metrics

To add:
    import time
    start = time.time()
    # Do work
    elapsed = time.time() - start
    print(f"Execution time: {elapsed:.3f}s")


# ============================================================================
# 8. TESTING
# ============================================================================

## Unit Tests

    # Test file parsing
    parser = FileParser()
    text = parser.parse_file(b"PDF_DATA", "pdf")
    assert len(text) > 0

    # Test chunking
    chunks = parser.chunk_text("Long text...")
    assert len(chunks) > 0

    # Test message creation
    msg = create_mcp_message("Sender", "Receiver", "TEST", {})
    assert msg.sender == "Sender"

## Integration Tests

    # Test full pipeline
    ingestion = IngestionAgent()
    retrieval = RetrievalAgent()
    llm = LLMResponseAgent()
    
    # Upload document
    msg = create_mcp_message(...)
    message_bus.publish(msg)
    
    # Verify flow

## E2E Tests

    # Test via UI
    # 1. Register user
    # 2. Upload document
    # 3. Ask question
    # 4. Verify answer


# ============================================================================
# 9. DEPLOYMENT
# ============================================================================

## Docker

    FROM python:3.11
    WORKDIR /app
    COPY requirements.txt .
    RUN pip install -r requirements.txt
    COPY . .
    CMD ["streamlit", "run", "app.py"]

## Environment Variables

    OPENAI_API_KEY=sk-...
    DATABASE_URL=sqlite:///users.db
    CHROMA_DB_PATH=./chroma_db
    EMBEDDING_MODEL=all-MiniLM-L6-v2

## Monitoring

    - Message count and latency
    - Agent response times
    - Error rates
    - Cache hit rates


# ============================================================================
# 10. COMMON ISSUES & SOLUTIONS
# ============================================================================

Q: "ChromaDB connection error"
A: Ensure chroma_db directory exists and has write permissions

Q: "SentenceTransformer model not downloading"
A: Set HF_HOME environment variable, check internet connection

Q: "Wikipedia API timeout"
A: Implement retry logic with exponential backoff

Q: "Out of memory with large documents"
A: Use streaming chunking, process in batches

Q: "Slow semantic search"
A: Enable ChromaDB indexing, reduce chunk overlap

---

Version: 1.0.0
Last Updated: April 2026
Maintained by: Chandana Kundena
