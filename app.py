"""
Agentic RAG Chatbot with Model Context Protocol (MCP)
Supports: PDF, PPTX, CSV, DOCX, TXT, Markdown, XLSX
"""

import streamlit as st
import hashlib
import sqlite3
import time
import os
import uuid
import io
from datetime import datetime
from typing import List, Dict, Any
from dataclasses import dataclass

# Try to import optional libraries with fallbacks
try:
    import PyPDF2
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

try:
    import docx
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

try:
    from pptx import Presentation
    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False

try:
    import pandas as pd
    HAS_EXCEL = True
except ImportError:
    HAS_EXCEL = False


# ============================================================================
# MCP PROTOCOL IMPLEMENTATION
# ============================================================================

class MCPMessageType:
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    PROCESS_REQUEST = "PROCESS_REQUEST"
    EMBEDDING_REQUEST = "EMBEDDING_REQUEST"
    RETRIEVAL_REQUEST = "RETRIEVAL_REQUEST"
    CONTEXT_RESPONSE = "CONTEXT_RESPONSE"
    LLM_RESPONSE = "LLM_RESPONSE"
    ERROR = "ERROR"


@dataclass
class MCPMessage:
    sender: str
    receiver: str
    type: str
    trace_id: str
    payload: Dict[str, Any]
    timestamp: str = None
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


class MCPMessageBus:
    def __init__(self):
        self.subscribers: Dict[str, List[callable]] = {}
        self.message_history: List[MCPMessage] = []
    
    def subscribe(self, agent_name: str, callback):
        if agent_name not in self.subscribers:
            self.subscribers[agent_name] = []
        self.subscribers[agent_name].append(callback)
    
    def publish(self, message: MCPMessage):
        self.message_history.append(message)
        if message.receiver in self.subscribers:
            for callback in self.subscribers[message.receiver]:
                try:
                    callback(message)
                except Exception as e:
                    print(f"Error: {e}")
    
    def get_history(self):
        return self.message_history[-20:]


message_bus = MCPMessageBus()


def create_mcp_message(sender: str, receiver: str, msg_type: str, payload: Dict) -> MCPMessage:
    return MCPMessage(
        sender=sender,
        receiver=receiver,
        type=msg_type,
        trace_id=str(uuid.uuid4())[:8],
        payload=payload
    )


# ============================================================================
# MULTI-FORMAT DOCUMENT PARSER
# ============================================================================

class DocumentParser:
    """Parses PDF, PPTX, CSV, DOCX, TXT, Markdown, Excel"""
    
    def parse(self, file_bytes: bytes, filename: str) -> str:
        ext = filename.split('.')[-1].lower()
        
        if ext == 'pdf':
            return self._parse_pdf(file_bytes)
        elif ext == 'docx':
            return self._parse_docx(file_bytes)
        elif ext == 'pptx':
            return self._parse_pptx(file_bytes)
        elif ext == 'csv':
            return self._parse_csv(file_bytes)
        elif ext in ['xlsx', 'xls']:
            return self._parse_excel(file_bytes)
        elif ext in ['txt', 'md', 'markdown']:
            return self._parse_text(file_bytes)
        else:
            return f"[Unsupported format: {ext}]\nFilename: {filename}\nSize: {len(file_bytes)} bytes"
    
    def _parse_pdf(self, file_bytes: bytes) -> str:
        if not HAS_PDF:
            return "[PDF parsing requires: pip install PyPDF2]"
        try:
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
            text = ""
            for page in pdf_reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"
            return text if text.strip() else "[PDF has no extractable text]"
        except Exception as e:
            return f"[PDF parse error: {str(e)}]"
    
    def _parse_docx(self, file_bytes: bytes) -> str:
        if not HAS_DOCX:
            return "[DOCX parsing requires: pip install python-docx]"
        try:
            doc = docx.Document(io.BytesIO(file_bytes))
            text = "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
            return text if text else "[DOCX has no text content]"
        except Exception as e:
            return f"[DOCX parse error: {str(e)}]"
    
    def _parse_pptx(self, file_bytes: bytes) -> str:
        if not HAS_PPTX:
            return "[PPTX parsing requires: pip install python-pptx]"
        try:
            prs = Presentation(io.BytesIO(file_bytes))
            text = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        text.append(shape.text)
            return "\n".join(text) if text else "[PPTX has no text content]"
        except Exception as e:
            return f"[PPTX parse error: {str(e)}]"
    
    def _parse_csv(self, file_bytes: bytes) -> str:
        try:
            content = file_bytes.decode('utf-8')
            lines = content.split('\n')
            return "\n".join(lines[:100])  # First 100 lines
        except Exception as e:
            return f"[CSV parse error: {str(e)}]"
    
    def _parse_excel(self, file_bytes: bytes) -> str:
        if not HAS_EXCEL:
            return "[Excel parsing requires: pip install pandas openpyxl]"
        try:
            df = pd.read_excel(io.BytesIO(file_bytes))
            return df.to_string()
        except Exception as e:
            return f"[Excel parse error: {str(e)}]"
    
    def _parse_text(self, file_bytes: bytes) -> str:
        try:
            return file_bytes.decode('utf-8')
        except:
            try:
                return file_bytes.decode('latin-1')
            except:
                return "[Text file decode error]"
    
    def chunk_text(self, text: str, chunk_size: int = 1000) -> List[str]:
        """Split text into chunks for retrieval"""
        if not text:
            return []
        words = text.split()
        chunks = []
        for i in range(0, len(words), chunk_size):
            chunk = " ".join(words[i:i+chunk_size])
            if chunk.strip():
                chunks.append(chunk)
        return chunks


# ============================================================================
# SIMPLE VECTOR STORE (no external dependencies)
# ============================================================================

class VectorStore:
    def __init__(self):
        self.documents = []  # List of dicts with name, chunks
    
    def add_document(self, name: str, chunks: List[str]):
        self.documents.append({
            "name": name,
            "chunks": chunks,
            "timestamp": datetime.now().isoformat()
        })
    
    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        """Keyword-based search (works without embeddings)"""
        query_words = set(query.lower().split())
        # Remove common stop words
        stop_words = {'what', 'is', 'are', 'the', 'a', 'an', 'and', 'of', 'to', 
                      'in', 'for', 'on', 'with', 'by', 'be', 'this', 'that', 'was', 'were'}
        query_words = {w for w in query_words if w not in stop_words and len(w) > 2}
        
        if not query_words:
            return []
        
        results = []
        for doc in self.documents:
            for idx, chunk in enumerate(doc["chunks"]):
                chunk_lower = chunk.lower()
                score = 0
                for word in query_words:
                    if word in chunk_lower:
                        score += 1
                # Exact phrase bonus
                if query.lower() in chunk_lower:
                    score += 5
                
                if score > 0:
                    results.append({
                        "text": chunk,
                        "source": doc["name"],
                        "score": min(score / (len(query_words) + 1), 1.0),
                        "chunk_idx": idx
                    })
        
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]
    
    def get_stats(self):
        total_chunks = sum(len(d["chunks"]) for d in self.documents)
        return {
            "document_count": len(self.documents),
            "chunk_count": total_chunks,
            "documents": [d["name"] for d in self.documents]
        }
    
    def clear(self):
        self.documents = []


# ============================================================================
# WIKIPEDIA FALLBACK
# ============================================================================

def search_wikipedia(query: str) -> tuple:
    """Search Wikipedia for answers (fallback when not in documents)"""
    try:
        import requests
        # Clean query
        clean = query.lower()
        for prefix in ['what is ', 'explain ', 'define ', 'tell me about ', 'what are ']:
            if clean.startswith(prefix):
                clean = clean.replace(prefix, '').strip()
        
        # Search Wikipedia
        search_url = "https://en.wikipedia.org/w/api.php"
        params = {
            'action': 'query',
            'format': 'json',
            'list': 'search',
            'srsearch': clean,
            'srlimit': 1
        }
        headers = {'User-Agent': 'Mozilla/5.0 (compatible; RAGBot/1.0)'}
        
        response = requests.get(search_url, params=params, headers=headers, timeout=5)
        if response.status_code == 200:
            data = response.json()
            if data.get('query', {}).get('search'):
                title = data['query']['search'][0]['title']
                
                # Get summary
                summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{title.replace(' ', '_')}"
                summary_resp = requests.get(summary_url, headers=headers, timeout=5)
                if summary_resp.status_code == 200:
                    summary_data = summary_resp.json()
                    extract = summary_data.get('extract', '')
                    if extract:
                        return extract, title
        return None, None
    except Exception:
        return None, None


# ============================================================================
# AGENTS (Ingestion, Retrieval, LLMResponse)
# ============================================================================

class BaseAgent:
    def __init__(self, name: str):
        self.name = name
        message_bus.subscribe(name, self.handle)
    
    def send(self, receiver: str, msg_type: str, payload: Dict):
        msg = create_mcp_message(self.name, receiver, msg_type, payload)
        message_bus.publish(msg)
    
    def handle(self, message: MCPMessage):
        pass


class IngestionAgent(BaseAgent):
    def __init__(self):
        super().__init__("IngestionAgent")
        self.parser = DocumentParser()
    
    def handle(self, message: MCPMessage):
        if message.type == MCPMessageType.DOCUMENT_UPLOAD:
            files = message.payload.get("files", [])
            processed = []
            
            for f in files:
                filename = f.get("name", "unknown")
                file_bytes = f.get("bytes", b"")
                
                # Parse document
                text = self.parser.parse(file_bytes, filename)
                chunks = self.parser.chunk_text(text)
                
                processed.append({
                    "filename": filename,
                    "chunks": chunks,
                    "char_count": len(text)
                })
            
            # Send to RetrievalAgent
            self.send("RetrievalAgent", MCPMessageType.EMBEDDING_REQUEST, {
                "documents": processed
            })


class RetrievalAgent(BaseAgent):
    def __init__(self):
        super().__init__("RetrievalAgent")
        self.store = VectorStore()
    
    def handle(self, message: MCPMessage):
        if message.type == MCPMessageType.EMBEDDING_REQUEST:
            docs = message.payload.get("documents", [])
            for doc in docs:
                self.store.add_document(doc["filename"], doc["chunks"])
            
            self.send("LLMResponseAgent", MCPMessageType.PROCESS_REQUEST, {
                "success": True,
                "stats": self.store.get_stats()
            })
        
        elif message.type == MCPMessageType.RETRIEVAL_REQUEST:
            query = message.payload.get("query", "")
            results = self.store.search(query, top_k=5)
            
            self.send("LLMResponseAgent", MCPMessageType.CONTEXT_RESPONSE, {
                "query": query,
                "chunks": results,
                "has_results": len(results) > 0
            })
    
    def get_stats(self):
        return self.store.get_stats()
    
    def has_documents(self):
        return len(self.store.documents) > 0


class LLMResponseAgent(BaseAgent):
    def __init__(self):
        super().__init__("LLMResponseAgent")
    
    def handle(self, message: MCPMessage):
        if message.type == MCPMessageType.CONTEXT_RESPONSE:
            query = message.payload.get("query", "")
            chunks = message.payload.get("chunks", [])
            has_results = message.payload.get("has_results", False)
            
            if has_results and chunks:
                # Answer from documents
                answer = "**📄 Answer from your documents:**\n\n"
                sources = []
                for i, chunk in enumerate(chunks[:3]):
                    answer += f"{chunk['text'][:500]}\n\n"
                    if len(chunk['text']) > 500:
                        answer += "...\n\n"
                    sources.append({
                        "source": chunk['source'],
                        "score": chunk['score'],
                        "excerpt": chunk['text'][:200]
                    })
                source_type = "documents"
            else:
                # Fallback to Wikipedia
                wiki_text, wiki_title = search_wikipedia(query)
                if wiki_text:
                    answer = f"**🌐 Wikipedia Fallback**\n\n*This information was not found in your documents.*\n\n{wiki_text[:800]}"
                    sources = [{"source": "Wikipedia", "title": wiki_title}]
                    source_type = "wikipedia"
                else:
                    answer = f"❌ **No Answer Found**\n\nI couldn't find information about '{query}' in your documents or Wikipedia.\n\n💡 Try asking about topics from your uploaded files."
                    sources = []
                    source_type = "none"
            
            self.send("UI", MCPMessageType.LLM_RESPONSE, {
                "query": query,
                "answer": answer,
                "source_type": source_type,
                "sources": sources
            })


# ============================================================================
# COORDINATOR
# ============================================================================

class Coordinator:
    def __init__(self):
        self.ingestion = IngestionAgent()
        self.retrieval = RetrievalAgent()
        self.llm = LLMResponseAgent()
        self.last_response = None
        
        # UI response handler
        def ui_handler(msg):
            if msg.type == MCPMessageType.LLM_RESPONSE:
                self.last_response = msg.payload
        message_bus.subscribe("UI", ui_handler)
    
    def process_documents(self, files: List[Dict]) -> Dict:
        self.last_response = None
        msg = create_mcp_message("Coordinator", "IngestionAgent", 
                                  MCPMessageType.DOCUMENT_UPLOAD, {"files": files})
        message_bus.publish(msg)
        
        # Wait for processing
        timeout = 30
        start = time.time()
        while self.last_response is None and time.time() - start < timeout:
            time.sleep(0.1)
        
        if self.last_response:
            return self.last_response
        return {"success": True}
    
    def ask(self, query: str) -> Dict:
        self.last_response = None
        msg = create_mcp_message("Coordinator", "RetrievalAgent",
                                  MCPMessageType.RETRIEVAL_REQUEST, {"query": query})
        message_bus.publish(msg)
        
        # Wait for response
        timeout = 15
        start = time.time()
        while self.last_response is None and time.time() - start < timeout:
            time.sleep(0.1)
        
        if self.last_response:
            return self.last_response
        return {"answer": "No response", "source_type": "error"}
    
    def get_stats(self):
        return self.retrieval.get_stats()
    
    def has_documents(self):
        return self.retrieval.has_documents()


# ============================================================================
# DATABASE (User Authentication)
# ============================================================================

DB_PATH = "users.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def register_user(username: str, password: str, full_name: str, email: str):
    if len(username) < 3:
        return False, "Username must be at least 3 characters"
    if len(password) < 6:
        return False, "Password must be at least 6 characters"
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT INTO users (username, password, full_name, email, created_at) VALUES (?,?,?,?,?)",
            (username, hash_password(password), full_name, email, datetime.now().isoformat())
        )
        conn.commit()
        conn.close()
        return True, "Registration successful!"
    except sqlite3.IntegrityError:
        return False, "Username already exists"


def login_user(username: str, password: str):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT username, full_name FROM users WHERE username=? AND password=?",
        (username, hash_password(password))
    ).fetchone()
    conn.close()
    if row:
        return True, {"username": row[0], "full_name": row[1]}
    return False, "Invalid credentials"


# ============================================================================
# STREAMLIT UI
# ============================================================================

st.set_page_config(page_title="Agentic RAG Chatbot", page_icon="🤖", layout="wide")

# Custom CSS
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.5rem;
        border-radius: 12px;
        margin-bottom: 1rem;
        text-align: center;
    }
    .message-trace {
        font-family: monospace;
        font-size: 0.7rem;
        color: #888;
        padding: 0.2rem;
    }
    .source-doc {
        background: rgba(99,102,241,0.1);
        border-left: 3px solid #6366f1;
        padding: 0.5rem;
        margin: 0.5rem 0;
        font-size: 0.8rem;
    }
    .source-wiki {
        background: rgba(245,158,11,0.1);
        border-left: 3px solid #f59e0b;
        padding: 0.5rem;
        margin: 0.5rem 0;
        font-size: 0.8rem;
    }
</style>
""", unsafe_allow_html=True)


def init_session():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if "user_name" not in st.session_state:
        st.session_state.user_name = ""
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "coordinator" not in st.session_state:
        st.session_state.coordinator = None
    if "docs_loaded" not in st.session_state:
        st.session_state.docs_loaded = False


def get_coordinator():
    if st.session_state.coordinator is None:
        with st.spinner("🤖 Initializing agents..."):
            st.session_state.coordinator = Coordinator()
    return st.session_state.coordinator


def login_page():
    st.markdown("""
    <div class="main-header">
        <h1>🤖 Agentic RAG Chatbot</h1>
        <p>Multi-format Document Q&A | Model Context Protocol</p>
        <p style="font-size:0.8rem">PDF · PPTX · CSV · DOCX · TXT · Markdown · Excel</p>
    </div>
    """, unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 1.5, 1])
    with col2:
        tab1, tab2 = st.tabs(["🔐 Login", "📝 Register"])
        
        with tab1:
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Login", use_container_width=True):
                    ok, result = login_user(username, password)
                    if ok:
                        st.session_state.authenticated = True
                        st.session_state.user_name = result["full_name"]
                        st.rerun()
                    else:
                        st.error(result)
        
        with tab2:
            with st.form("register"):
                username = st.text_input("Username")
                fullname = st.text_input("Full Name")
                email = st.text_input("Email")
                password = st.text_input("Password", type="password")
                confirm = st.text_input("Confirm Password", type="password")
                if st.form_submit_button("Register", use_container_width=True):
                    if password != confirm:
                        st.error("Passwords don't match")
                    else:
                        ok, msg = register_user(username, password, fullname, email)
                        if ok:
                            st.success(msg + " Please login!")
                        else:
                            st.error(msg)


def main_page():
    coordinator = get_coordinator()
    
    # Header
    st.markdown(f"""
    <div class="main-header">
        <h1>🤖 Agentic RAG Chatbot</h1>
        <p>Welcome, {st.session_state.user_name}! 👋</p>
    </div>
    """, unsafe_allow_html=True)
    
    # Stats
    stats = coordinator.get_stats() if st.session_state.docs_loaded else {"document_count": 0, "chunk_count": 0}
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📄 Documents", stats.get("document_count", 0))
    col2.metric("📦 Chunks", stats.get("chunk_count", 0))
    col3.metric("💬 Questions", len(st.session_state.chat_history))
    col4.metric("⚡ Status", "✅ Ready" if st.session_state.docs_loaded else "📤 Upload")
    
    st.markdown("---")
    
    # Two columns
    left, right = st.columns([1, 1.5], gap="large")
    
    # LEFT: File Upload
    with left:
        st.markdown("### 📤 Upload Documents")
        st.caption("Supported: PDF, PPTX, CSV, DOCX, TXT, MD, XLSX")
        
        uploaded = st.file_uploader(
            "Choose files",
            type=['pdf', 'pptx', 'csv', 'docx', 'txt', 'md', 'xlsx', 'xls'],
            accept_multiple_files=True,
            label_visibility="collapsed"
        )
        
        if uploaded:
            st.info(f"📁 {len(uploaded)} file(s) selected")
            
            if st.button("⚡ Process & Index", type="primary", use_container_width=True):
                files_payload = []
                for f in uploaded:
                    f.seek(0)
                    files_payload.append({
                        "name": f.name,
                        "bytes": f.read()
                    })
                
                with st.spinner("📖 Parsing documents..."):
                    coordinator.process_documents(files_payload)
                    st.session_state.docs_loaded = True
                    st.success(f"✅ {len(uploaded)} document(s) indexed!")
                    time.sleep(1)
                    st.rerun()
        
        # Show MCP messages
        with st.expander("📡 MCP Message Trace", expanded=False):
            messages = message_bus.get_history()
            for msg in messages[-8:]:
                st.markdown(f"""
                <div class="message-trace">
                [{msg.type[:12]}] <b>{msg.sender}</b> → <b>{msg.receiver}</b><br>
                trace: {msg.trace_id}
                </div>
                <hr>
                """, unsafe_allow_html=True)
    
    # RIGHT: Chat
    with right:
        st.markdown("### 💬 Ask Questions")
        
        # Chat history
        for chat in st.session_state.chat_history:
            st.chat_message("user").write(chat["question"])
            with st.chat_message("assistant"):
                st.markdown(chat["answer"])
                if chat.get("source") == "wikipedia":
                    st.info("🌐 Wikipedia (not in your documents)")
                elif chat.get("source") == "documents":
                    st.success("📄 From your documents")
        
        # Input
        if not st.session_state.docs_loaded:
            st.warning("⚠️ Please upload documents first!")
        else:
            prompt = st.chat_input("Ask about your documents...")
            if prompt:
                st.chat_message("user").write(prompt)
                with st.chat_message("assistant"):
                    with st.spinner("🔍 Searching..."):
                        result = coordinator.ask(prompt)
                        st.markdown(result.get("answer", "No response"))
                        if result.get("source_type") == "wikipedia":
                            st.info("🌐 Wikipedia (not in your documents)")
                        elif result.get("source_type") == "documents":
                            st.success("📄 From your documents")
                
                st.session_state.chat_history.append({
                    "question": prompt,
                    "answer": result.get("answer", ""),
                    "source": result.get("source_type", "none")
                })
                st.rerun()


# ============================================================================
# MAIN
# ============================================================================

def main():
    init_db()
    init_session()
    
    if not st.session_state.authenticated:
        login_page()
    else:
        main_page()


if __name__ == "__main__":
    main()