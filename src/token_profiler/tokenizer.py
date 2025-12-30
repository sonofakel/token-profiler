"""Token counting using tiktoken for accurate LLM token estimation."""

from dataclasses import dataclass
from typing import Optional

import tiktoken


# Common encoding mappings for different models
ENCODING_MAP = {
    # OpenAI models
    "gpt-4": "cl100k_base",
    "gpt-4-turbo": "cl100k_base",
    "gpt-4o": "o200k_base",
    "gpt-3.5-turbo": "cl100k_base",
    # Claude models (use cl100k_base as approximation)
    "claude-3": "cl100k_base",
    "claude-3.5": "cl100k_base",
    "claude-opus": "cl100k_base",
    "claude-sonnet": "cl100k_base",
    # Default encodings
    "cl100k_base": "cl100k_base",
    "o200k_base": "o200k_base",
    "p50k_base": "p50k_base",
}

DEFAULT_ENCODING = "cl100k_base"


@dataclass
class TokenResult:
    """Result of token counting for a single piece of content."""
    
    token_count: int
    encoding_name: str
    char_count: int
    line_count: int
    
    @property
    def tokens_per_line(self) -> float:
        """Average tokens per line."""
        if self.line_count == 0:
            return 0.0
        return self.token_count / self.line_count
    
    @property
    def chars_per_token(self) -> float:
        """Average characters per token."""
        if self.token_count == 0:
            return 0.0
        return self.char_count / self.token_count


class TokenCounter:
    """Count tokens using tiktoken encodings."""
    
    def __init__(self, encoding: str = DEFAULT_ENCODING):
        """
        Initialize TokenCounter with specified encoding.
        
        Args:
            encoding: Tiktoken encoding name or model name.
                     Supported: cl100k_base, o200k_base, p50k_base,
                     or model names like gpt-4, claude-3, etc.
        """
        self.encoding_name = ENCODING_MAP.get(encoding, encoding)
        try:
            self._encoder = tiktoken.get_encoding(self.encoding_name)
        except (KeyError, ValueError):
            # Fall back to default if encoding not found
            self.encoding_name = DEFAULT_ENCODING
            self._encoder = tiktoken.get_encoding(DEFAULT_ENCODING)
    
    def count(self, content: str) -> TokenResult:
        """
        Count tokens in the given content.
        
        Args:
            content: Text content to tokenize.
            
        Returns:
            TokenResult with token count and metadata.
        """
        tokens = self._encoder.encode(content)
        lines = content.split("\n")
        
        return TokenResult(
            token_count=len(tokens),
            encoding_name=self.encoding_name,
            char_count=len(content),
            line_count=len(lines),
        )
    
    def count_file(self, file_path: str, encoding: str = "utf-8") -> Optional[TokenResult]:
        """
        Count tokens in a file.
        
        Args:
            file_path: Path to the file to read.
            encoding: File encoding (default: utf-8).
            
        Returns:
            TokenResult if successful, None if file cannot be read.
        """
        try:
            with open(file_path, "r", encoding=encoding, errors="replace") as f:
                content = f.read()
            return self.count(content)
        except (OSError, IOError):
            return None
    
    @classmethod
    def list_encodings(cls) -> list[str]:
        """List available encoding names."""
        return list(ENCODING_MAP.keys())
