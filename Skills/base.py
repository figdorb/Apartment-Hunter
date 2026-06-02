"""
base.py — Abstract Skill interface
===================================
Every skill in this package inherits from this class and implements run().
The unified interface ensures all skills are composable and can be
wrapped identically by the MCP server.
"""
from abc import ABC, abstractmethod


class Skill(ABC):
    """
    Abstract base class for all reusable skills.

    Each subclass declares:
        name         — machine-readable identifier (used as the MCP tool name)
        description  — human-readable summary (shown to the LLM for tool selection)
        input_schema — JSON Schema dict describing accepted inputs
        output_schema— JSON Schema dict describing return structure

    Every run() call returns a dict that always contains:
        "ok": True   on success  (plus result fields)
        "ok": False  on failure  (plus "error": str)
    """

    name: str = ""
    description: str = ""
    input_schema: dict = {}
    output_schema: dict = {}

    @abstractmethod
    def run(self, inputs: dict) -> dict:
        """
        Execute the skill.

        Args:
            inputs: dict matching this skill's input_schema

        Returns:
            dict with at minimum {"ok": bool}
        """

    # ------------------------------------------------------------------
    # Convenience constructors for consistent return shapes
    # ------------------------------------------------------------------
    @staticmethod
    def success(**fields) -> dict:
        """Return a successful result dict."""
        return {"ok": True, **fields}

    @staticmethod
    def error(message: str, **extra) -> dict:
        """Return a failure result dict."""
        return {"ok": False, "error": message, **extra}
