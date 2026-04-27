"""MCP Message Bus - Core communication infrastructure for agents"""
import uuid
import json
from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Dict, List, Callable, Any, Optional
from enum import Enum


class MCPMessageType(Enum):
    """Message types for MCP communication"""
    # Document ingestion
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    INGEST_RESPONSE = "INGEST_RESPONSE"

    # Retrieval operations
    EMBEDDING_REQUEST = "EMBEDDING_REQUEST"
    RETRIEVAL_REQUEST = "RETRIEVAL_REQUEST"
    RETRIEVAL_RESULT = "RETRIEVAL_RESULT"

    # LLM operations
    CONTEXT_RESPONSE = "CONTEXT_RESPONSE"
    LLM_REQUEST = "LLM_REQUEST"
    LLM_RESPONSE = "LLM_RESPONSE"

    # Coordinator
    QUERY_REQUEST = "QUERY_REQUEST"
    COORDINATOR_COMMAND = "COORDINATOR_COMMAND"

    # Fallback
    WIKI_FALLBACK = "WIKI_FALLBACK"
    WIKIPEDIA_RESULT = "WIKIPEDIA_RESULT"

    # General
    ERROR = "ERROR"
    STATUS_UPDATE = "STATUS_UPDATE"


@dataclass
class MCPMessage:
    """Standardized MCP message structure"""
    type: str
    sender: str
    receiver: str
    trace_id: str
    payload: Dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str, indent=2)


def create_mcp_message(
    sender: str,
    receiver: str,
    msg_type: str,
    payload: Dict,
    trace_id: Optional[str] = None
) -> MCPMessage:
    """Factory function to create MCP messages"""
    return MCPMessage(
        type=msg_type,
        sender=sender,
        receiver=receiver,
        trace_id=trace_id or f"{sender[:4]}-{str(uuid.uuid4())[:8]}",
        payload=payload,
    )


class MCPMessageBus:
    """Central in-memory message bus for synchronous agent communication"""

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self.message_history: List[MCPMessage] = []
        self.results: Dict[str, Any] = {}

    def subscribe(self, agent_name: str, callback: Callable):
        """Subscribe an agent to receive messages directed at it"""
        if agent_name not in self.subscribers:
            self.subscribers[agent_name] = []
        if callback not in self.subscribers[agent_name]:
            self.subscribers[agent_name].append(callback)
        print(f"[MessageBus] {agent_name} subscribed")

    def publish(self, message: MCPMessage) -> None:
        """Publish a message to the appropriate receiver synchronously"""
        self.message_history.append(message)
        print(
            f"[MessageBus] {message.type} | {message.sender} → {message.receiver} "
            f"| trace={message.trace_id}"
        )

        callbacks = self.subscribers.get(message.receiver, [])
        if not callbacks:
            print(f"[MessageBus] ⚠ No subscribers for '{message.receiver}'")
            return

        for callback in callbacks:
            try:
                callback(message)
            except Exception as e:
                print(f"[MessageBus] ✗ Error in callback for {message.receiver}: {e}")

    def store_result(self, trace_id: str, result: Any):
        """Store a result for retrieval by trace_id"""
        self.results[trace_id] = result

    def get_result(self, trace_id: str) -> Any:
        """Retrieve stored result by trace_id"""
        return self.results.get(trace_id)

    def get_history(self, agent_name: str = None) -> List[MCPMessage]:
        """Get message history, optionally filtered by agent"""
        if agent_name:
            return [
                m for m in self.message_history
                if m.sender == agent_name or m.receiver == agent_name
            ]
        return self.message_history

    def clear(self):
        """Clear all history and stored results"""
        self.message_history.clear()
        self.results.clear()


# Global singleton message bus
message_bus = MCPMessageBus()
