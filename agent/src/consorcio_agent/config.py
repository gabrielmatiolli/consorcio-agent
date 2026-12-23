import os
from pathlib import Path

from dotenv import load_dotenv

# The keys generated for the local Langfuse, if it was set up.
load_dotenv(Path(__file__).parents[3] / "langfuse" / ".env")

MCP_URL = os.getenv("MCP_URL", "http://localhost:5092/mcp")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
LANGFUSE_URL = os.getenv("LANGFUSE_BASE_URL", "http://localhost:3000")
TRACING = os.getenv("TRACING", "1") == "1" and "LANGFUSE_PUBLIC_KEY" in os.environ
