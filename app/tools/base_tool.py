# mcp-orchestration/app/tools/base_tool.py - BASE TOOL CLASS
from abc import ABC, abstractmethod
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

class BaseTool(ABC):
    """Base class for all MCP tools"""
    
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
        logger.info(f"🔧 Tool initialized: {self.name}")
    
    @abstractmethod
    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the tool with given parameters"""
        pass
    
    def validate_params(self, params: Dict[str, Any]) -> bool:
        """Validate parameters - override in subclasses if needed"""
        return True
    
    def __str__(self) -> str:
        return f"{self.name}: {self.description}"