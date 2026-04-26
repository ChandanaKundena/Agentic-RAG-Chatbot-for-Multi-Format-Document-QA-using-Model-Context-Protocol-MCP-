"""Base Agent class with MCP integration"""
from abc import ABC, abstractmethod
from typing import Optional
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.message_bus import message_bus, MCPMessage, create_mcp_message


class BaseAgent(ABC):
    """Abstract base class for all agents with MCP communication"""
    
    def __init__(self, name: str):
        self.name = name
        self.message_bus = message_bus
        self.message_bus.subscribe(name, self.handle_message)
    
    @abstractmethod
    def handle_message(self, message: MCPMessage):
        """Handle incoming MCP messages"""
        pass
    
    def send_message(self, receiver: str, msg_type: str, payload: dict):
        """Send structured MCP message to another agent"""
        message = create_mcp_message(
            sender=self.name,
            receiver=receiver,
            msg_type=msg_type,
            payload=payload
        )
        self.message_bus.publish(message)
        return message.trace_id
    
    def log(self, message: str):
        print(f"[{self.name}] {message}")