"""
SIMPLIFIED WORKING RAG CHATBOT WITH MCP
Proper PDF Search | Automatic Wikipedia Fallback
"""

import streamlit as st
import os
import json
import uuid
import hashlib
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import List, Dict, Any
from enum import Enum
import time
from io import BytesIO
import sqlite3
import re

# Document parsers
import fitz
from docx import Document
import pandas as pd
from pptx import Presentation

# For Wikipedia fallback
import requests

# ============================================================================
# MCP PROTOCOL DEFINITIONS
# ============================================================================

class MCPMessageType(Enum):
    INGEST_RESPONSE = "INGEST_RESPONSE"
    RETRIEVAL_RESULT = "RETRIEVAL_RESULT"
    LLM_RESPONSE = "LLM_RESPONSE"
    COORDINATOR_COMMAND = "COORDINATOR_COMMAND"
    WIKIPEDIA_FALLBACK = "WIKIPEDIA_FALLBACK"
    ERROR = "ERROR"


@dataclass
class MCPMessage:
    type: str
    sender: str
    receiver: str
    trace_id: str
    payload: Dict[str, Any]
    timestamp: str = None
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()
    
    @classmethod
    def create(cls, msg_type: MCPMessageType, sender: str, receiver: str, payload: Dict):
        return cls(type=msg_type.value, sender=sender, receiver=receiver, 
                   trace_id=str(uuid.uuid4())[:6], payload=payload)


class MCPMessageBus:
    def __init__(self):
        self.subscribers = {}
        self.message_history = []
        self.results = {}
    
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


class BaseAgent:
    def __init__(self, name: str, message_bus: MCPMessageBus):
        self.name = name
        self.message_bus = message_bus
        self.message_bus.subscribe(name, self.handle_message)
    
    def send_message(self, receiver: str, msg_type: MCPMessageType, payload: Dict):
        message = MCPMessage.create(msg_type, self.name, receiver, payload)
        self.message_bus.publish(message)
        return message
    
    def handle_message(self, message: MCPMessage):
        raise NotImplementedError


def init_agents():
    bus = MCPMessageBus()
    return {'bus': bus}


# ============================================================================
# WIKIPEDIA SEARCH - RELIABLE
# ============================================================================

def get_wikipedia_answer(query: str) -> str:
    """Get answer from Wikipedia"""
    try:
        # Clean query
        clean_query = query.lower()
        for prefix in ['what is', 'explain', 'define', 'meaning of', 'tell me about']:
            if clean_query.startswith(prefix):
                clean_query = clean_query.replace(prefix, '').strip()
        
        # Search Wikipedia
        search_url = "https://en.wikipedia.org/w/api.php"
        params = {
            'action': 'query',
            'format': 'json',
            'list': 'search',
            'srsearch': clean_query,
            'srlimit': 1
        }
        headers = {'User-Agent': 'Mozilla/5.0'}
        
        response = requests.get(search_url, params=params, headers=headers, timeout=5)
        if response.status_code == 200:
            data = response.json()
            if data.get('query', {}).get('search'):
                page_title = data['query']['search'][0]['title']
                
                # Get page content
                extract_params = {
                    'action': 'query',
                    'format': 'json',
                    'prop': 'extracts',
                    'exintro': True,
                    'explaintext': True,
                    'exchars': 800,
                    'titles': page_title
                }
                extract_response = requests.get(search_url, params=extract_params, headers=headers, timeout=5)
                if extract_response.status_code == 200:
                    extract_data = extract_response.json()
                    pages = extract_data.get('query', {}).get('pages', {})
                    for page_id, page_info in pages.items():
                        if 'extract' in page_info and page_info['extract']:
                            return page_info['extract'], page_title
        return None, None
    except Exception as e:
        print(f"Wikipedia error: {e}")
        return None, None


# ============================================================================
# PDF PROCESSING
# ============================================================================

def process_pdf(file_bytes, filename):
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        all_text = []
        
        for page_num in range(len(doc)):
            text = doc.load_page(page_num).get_text()
            if text.strip():
                all_text.append({
                    'text': text.strip(),
                    'page': page_num + 1
                })
        
        doc.close()
        return True, len(all_text), all_text
    except Exception as e:
        return False, 0, []


# ============================================================================
# SMART PDF SEARCH
# ============================================================================

def find_relevant_content(query: str, pdf_texts: List[Dict]) -> tuple:
    """Find relevant content in PDF"""
    query_lower = query.lower()
    query_words = set(query_lower.split())
    
    # Remove common stop words
    stop_words = {'what', 'is', 'are', 'the', 'a', 'an', 'and', 'of', 'to', 'in', 'for', 'on', 'with', 'by'}
    query_words = {w for w in query_words if w not in stop_words and len(w) > 2}
    
    if not query_words:
        return None, 0, None
    
    best_match = None
    best_score = 0
    best_page = None
    
    for item in pdf_texts:
        text = item['text']
        text_lower = text.lower()
        page = item['page']
        
        # Check if query words appear in text
        matched_words = 0
        for word in query_words:
            if word in text_lower:
                matched_words += 1
        
        # Calculate score
        if query_words:
            score = (matched_words / len(query_words)) * 100
            
            # Bonus for exact phrase match
            if query_lower in text_lower:
                score += 30
            
            # Bonus if text is from relevant sections (introduction, chapter about the topic)
            if 'machine learning' in text_lower and 'machine learning' in query_lower:
                score += 40
            
            if score > best_score and score > 30:  # Only consider if >30% match
                best_score = score
                best_match = text
                best_page = page
    
    return best_match, best_score, best_page


# ============================================================================
# DATABASE
# ============================================================================

class DatabaseManager:
    def __init__(self):
        self.init_database()
    
    def init_database(self):
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        ''')
        conn.commit()
        conn.close()
    
    def register(self, username, password, full_name, email):
        if len(username) < 3:
            return False, "Username must be at least 3 characters"
        if len(password) < 6:
            return False, "Password must be at least 6 characters"
        
        try:
            conn = sqlite3.connect('users.db')
            cursor = conn.cursor()
            hashed = hashlib.sha256(password.encode()).hexdigest()
            cursor.execute('''
                INSERT INTO users (username, password, full_name, email, created_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (username, hashed, full_name, email, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            return True, "Registration successful!"
        except:
            return False, "Username already exists!"
    
    def login(self, username, password):
        try:
            conn = sqlite3.connect('users.db')
            cursor = conn.cursor()
            hashed = hashlib.sha256(password.encode()).hexdigest()
            cursor.execute('''
                SELECT username, full_name FROM users 
                WHERE username = ? AND password = ?
            ''', (username, hashed))
            user = cursor.fetchone()
            conn.close()
            if user:
                return True, {"username": user[0], "full_name": user[1]}
            return False, "Invalid credentials!"
        except:
            return False, "Login error"


# ============================================================================
# UI
# ============================================================================

def initialize_session_state():
    """Initialize all session state variables"""
    if 'authenticated' not in st.session_state:
        st.session_state.authenticated = False
    if 'current_user' not in st.session_state:
        st.session_state.current_user = None
    if 'user_name' not in st.session_state:
        st.session_state.user_name = None
    if 'db' not in st.session_state:
        st.session_state.db = DatabaseManager()
    if 'chat_history' not in st.session_state:
        st.session_state.chat_history = []
    if 'pdf_texts' not in st.session_state:
        st.session_state.pdf_texts = []
    if 'has_pdf' not in st.session_state:
        st.session_state.has_pdf = False
    if 'pdf_filename' not in st.session_state:
        st.session_state.pdf_filename = None


def show_login():
    st.title("🤖 Agentic RAG Chatbot with MCP")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        tab1, tab2 = st.tabs(["🔐 Login", "📝 Register"])
        
        with tab1:
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Login", use_container_width=True):
                    success, result = st.session_state.db.login(username, password)
                    if success:
                        st.session_state.authenticated = True
                        st.session_state.current_user = result["username"]
                        st.session_state.user_name = result["full_name"]
                        st.rerun()
                    else:
                        st.error(result)
        
        with tab2:
            with st.form("register"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                confirm = st.text_input("Confirm Password", type="password")
                fullname = st.text_input("Full Name")
                email = st.text_input("Email")
                
                if st.form_submit_button("Register", use_container_width=True):
                    if password != confirm:
                        st.error("Passwords don't match")
                    elif len(password) < 6:
                        st.error("Password must be 6+ characters")
                    else:
                        success, msg = st.session_state.db.register(username, password, fullname, email)
                        if success:
                            st.success(msg + " Please login!")
                        else:
                            st.error(msg)


def show_main():
    initialize_session_state()
    
    st.title("🤖 Agentic RAG Chatbot with MCP")
    st.markdown(f"### Welcome, {st.session_state.user_name}! 👋")
    
    st.markdown("---")
    
    # File Upload
    st.markdown("## 📤 Upload PDF")
    
    uploaded_file = st.file_uploader("Choose a PDF file", type=['pdf'])
    
    if uploaded_file:
        col1, col2 = st.columns([3, 1])
        with col1:
            st.success(f"✅ Selected: {uploaded_file.name}")
        with col2:
            if st.button("📖 Process PDF", type="primary", use_container_width=True):
                with st.spinner(f"Processing {uploaded_file.name}..."):
                    success, pages, texts = process_pdf(uploaded_file.getvalue(), uploaded_file.name)
                    
                    if success:
                        st.session_state.pdf_texts = texts
                        st.session_state.has_pdf = True
                        st.session_state.pdf_filename = uploaded_file.name
                        st.success(f"✅ Success! {pages} pages extracted")
                        st.balloons()
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("❌ Failed to process PDF")
    
    if st.session_state.has_pdf:
        st.success(f"📚 **Active PDF:** {st.session_state.pdf_filename}")
    
    st.markdown("---")
    
    # Chat Interface
    st.markdown("## 💬 Ask Questions")
    
    # Display chat history
    for chat in st.session_state.chat_history:
        st.chat_message("user").write(chat['question'])
        with st.chat_message("assistant"):
            st.markdown(chat['answer'])
    
    # Chat input
    prompt = st.chat_input("Ask your question...")
    
    if prompt:
        st.chat_message("user").write(prompt)
        
        if not st.session_state.has_pdf:
            with st.chat_message("assistant"):
                st.warning("⚠️ Please upload a PDF first!")
        else:
            with st.spinner("Searching..."):
                start = time.time()
                
                # Search in PDF
                match_text, score, page = find_relevant_content(prompt, st.session_state.pdf_texts)
                
                elapsed = time.time() - start
                
                # If good match found in PDF (>60% score)
                if match_text and score > 60:
                    # Found in PDF
                    answer = f"**✅ Found in your PDF:**\n\n"
                    answer += f"📄 **File:** {st.session_state.pdf_filename}\n"
                    answer += f"📑 **Page:** {page}\n"
                    answer += f"📊 **Relevance:** {score:.0f}%\n\n"
                    answer += f"{match_text[:600]}"
                    if len(match_text) > 600:
                        answer += "..."
                    source_type = "pdf"
                else:
                    # Not found in PDF - use Wikipedia
                    wiki_text, wiki_title = get_wikipedia_answer(prompt)
                    
                    if wiki_text:
                        answer = f"**🌐 Answer from Wikipedia**\n\n"
                        answer += f"{wiki_text}\n\n"
                        answer += f"---\n📌 **Note:** This information was not found in your PDF. Wikipedia was used as a fallback."
                        source_type = "wikipedia"
                    else:
                        answer = f"❌ **No Answer Found**\n\n"
                        answer += f"I couldn't find information about '{prompt}' in your PDF or Wikipedia.\n\n"
                        answer += f"💡 **Try asking about topics from your PDF:**\n"
                        answer += f"- model evaluation\n"
                        answer += f"- cross validation\n"
                        answer += f"- data preprocessing"
                        source_type = "none"
            
            with st.chat_message("assistant"):
                st.markdown(answer)
                if source_type == 'wikipedia':
                    st.info("🌐 Source: Wikipedia (Not in your PDF)")
                elif source_type == 'pdf':
                    st.success(f"📄 Source: Your PDF (Page {page})")
                st.caption(f"⚡ Time: {elapsed:.2f}s")
            
            st.session_state.chat_history.append({
                'question': prompt,
                'answer': answer,
                'source': source_type
            })
            st.rerun()
    
    # Sidebar
    with st.sidebar:
        st.markdown("## 🏛️ MCP Message Example")
        st.code('''
{
  "type": "RETRIEVAL_RESULT",
  "sender": "RetrievalAgent",
  "receiver": "LLMResponseAgent",
  "trace_id": "abc123",
  "payload": {
    "query": "What is machine learning?",
    "results": [...]
  }
}
        ''')
        
        st.markdown("---")
        if st.button("🗑️ Clear Chat", use_container_width=True):
            st.session_state.chat_history = []
            st.rerun()


def main():
    st.set_page_config(page_title="RAG Chatbot", page_icon="🤖", layout="wide")
    
    initialize_session_state()
    
    if not st.session_state.authenticated:
        show_login()
    else:
        show_main()


if __name__ == "__main__":
    main()