import json
import re
from abc import ABC, abstractmethod

from pydantic import BaseModel


class OCROutput(BaseModel):
    """Structured output schema shared across providers."""
    markdown: str


class EditOutput(BaseModel):
    """Structured output schema for text-edit responses."""
    edited_text: str


class ProviderError(Exception):
    """Provider-agnostic error with HTTP status hint and stable code."""

    def __init__(self, message: str, *, status_code: int = 502, code: str = "provider_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class ProviderTimeoutError(ProviderError):
    def __init__(self, message: str):
        super().__init__(message, status_code=504, code="provider_timeout")


class ProviderUnreachableError(ProviderError):
    def __init__(self, message: str):
        super().__init__(message, status_code=502, code="provider_unreachable")


_OUTPUT_KEYS = ("markdown", "markdown_text", "edited_text", "text", "content", "output", "result")

_FENCE_OPEN_RE = re.compile(r"^```(?:markdown)?\s*\n?", re.IGNORECASE)
_FENCE_CLOSE_RE = re.compile(r"\n?```\s*$")
_PREAMBLE_RE = re.compile(
    r"^\s*(?:"
    r"here(?:'s| is)\s+(?:the\s+)?"
    r"(?:edited|transcribed|extracted|markdown|text|output|result)[^\n]*?:?"
    r"|edited text:?"
    r"|the edited text:?"
    r"|transcribed (?:text|markdown):?"
    r")\s*\n+",
    re.IGNORECASE,
)


def normalize_llm_output(raw: str) -> str:
    """Normalize an LLM text response.

    Handles three artifacts from models that bypass structured output or go off-schema:
    1. JSON-object wrapping (``{"markdown_text": "..."}``) -> unwrap to the first known key's value.
    2. Enclosing markdown code fences.
    3. Common leading preambles ("Here is the edited text:").
    """
    if not raw:
        return ""
    s = raw.strip()
    if s.startswith("{") and s.endswith("}"):
        try:
            obj = json.loads(s)
        except (ValueError, TypeError):
            obj = None
        if isinstance(obj, dict):
            for k in _OUTPUT_KEYS:
                v = obj.get(k)
                if isinstance(v, str):
                    s = v.strip()
                    break
    s = _FENCE_OPEN_RE.sub("", s).strip()
    s = _FENCE_CLOSE_RE.sub("", s).strip()
    s = _PREAMBLE_RE.sub("", s).strip()
    return s


class OCRProvider(ABC):
    name: str

    @abstractmethod
    async def process_image(
        self,
        image_base64: str,
        mime_type: str,
        contains_latex: bool,
        contains_diagrams: bool,
        custom_instructions: str = "",
    ) -> str:
        ...

    @abstractmethod
    async def edit_text(self, text: str, instruction: str) -> str:
        ...
