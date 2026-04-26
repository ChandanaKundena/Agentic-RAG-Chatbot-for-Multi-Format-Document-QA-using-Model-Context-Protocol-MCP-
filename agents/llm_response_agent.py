"""LLM Response Agent - Generates answers using context or Wikipedia"""
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Dict, Any
import openai
from utils.wikipedia_fallback import WikipediaSearch

from agents.base_agent import BaseAgent
from mcp.message_bus import MCPMessage, MCPMessageType


class LLMResponseAgent(BaseAgent):
    """Generates final responses using LLM with context or Wikipedia"""
    
    def __init__(self, api_key: str = None):
        super().__init__("LLMResponseAgent")
        
        # Initialize OpenAI (optional - can use free models)
        if api_key:
            openai.api_key = api_key
            self.use_openai = True
        else:
            self.use_openai = False
        
        self.wikipedia = WikipediaSearch()
        self.conversation_history = []
    
    def handle_message(self, message: MCPMessage):
        """Process incoming MCP messages"""
        if message.type == MCPMessageType.CONTEXT_RESPONSE.value:
            self._generate_response(message.payload)
        elif message.type == MCPMessageType.LLM_REQUEST.value:
            self._process_llm_request(message.payload)
    
    def _generate_response(self, payload: Dict):
        """Generate final answer using LLM"""
        query = payload.get("query", "")
        top_chunks = payload.get("top_chunks", [])
        has_context = payload.get("has_context", False)
        use_wiki = payload.get("use_wiki", False)
        
        response_text = ""
        sources_used = []
        
        if use_wiki or (not has_context and len(top_chunks) == 0):
            # Fallback to Wikipedia
            wiki_result = self.wikipedia.search(query)
            if wiki_result["success"]:
                response_text = wiki_result["content"]
                sources_used = [{"source": "Wikipedia", "url": wiki_result["url"]}]
                self.log(f"Used Wikipedia fallback for: {query}")
            else:
                response_text = wiki_result["error"]
        elif has_context and top_chunks:
            # Use retrieved document context
            response_text = self._generate_llm_response(query, top_chunks)
            sources_used = [{"source": "Uploaded Document", "chunk_index": i} 
                          for i in range(len(top_chunks))]
        else:
            response_text = "No relevant information found in the uploaded documents. Try uploading documents related to your question or ask a different question."
        
        # Store in conversation history
        self.conversation_history.append({
            "query": query,
            "response": response_text,
            "sources": sources_used
        })
        
        # Trim history if too long
        if len(self.conversation_history) > 10:
            self.conversation_history = self.conversation_history[-10:]
        
        # Send response back to UI
        self.send_message(
            "UI",
            MCPMessageType.LLM_RESPONSE.value,
            {
                "query": query,
                "response": response_text,
                "sources": sources_used,
                "has_context": has_context,
                "used_wiki": use_wiki or not has_context
            }
        )
    
    def _generate_llm_response(self, query: str, context_chunks: List[str]) -> str:
        """Generate response using LLM with context"""
        context = "\n\n".join(context_chunks)
        
        prompt = f"""You are a helpful assistant that answers questions based on the provided context.

Context from uploaded documents:
{context}

Question: {query}

Instructions:
1. Answer ONLY based on the context provided above
2. If the answer is not in the context, say "I cannot find this information in the uploaded documents."
3. Be concise and accurate
4. If relevant, cite specific parts of the context

Answer:"""
        
        # Try using OpenAI if available
        if self.use_openai:
            try:
                response = openai.ChatCompletion.create(
                    model="gpt-3.5-turbo",
                    messages=[
                        {"role": "system", "content": "You are a helpful document QA assistant."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=500,
                    temperature=0.3
                )
                return response.choices[0].message.content
            except Exception as e:
                self.log(f"OpenAI error: {e}, falling back to local response")
        
        # Simple fallback response generation
        if len(context_chunks) > 0:
            # Extract relevant sentences from context
            response = f"Based on the uploaded documents:\n\n"
            for i, chunk in enumerate(context_chunks[:3]):
                # Take first 300 chars of each chunk as summary
                response += f"• {chunk[:300]}...\n\n"
            return response
        else:
            return "No relevant context found in the uploaded documents to answer your question."
    
    def _process_llm_request(self, payload: Dict):
        """Process direct LLM requests"""
        query = payload.get("query", "")
        self._generate_response({"query": query, "top_chunks": [], "has_context": False})