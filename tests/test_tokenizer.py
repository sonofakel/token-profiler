"""Tests for the tokenizer module."""

import tempfile
import os
import pytest

from token_profiler.tokenizer import TokenCounter, TokenResult, DEFAULT_ENCODING


class TestTokenResult:
    """Tests for TokenResult dataclass."""
    
    def test_tokens_per_line_calculation(self):
        """Test tokens per line calculation."""
        result = TokenResult(
            token_count=100,
            encoding_name="cl100k_base",
            char_count=400,
            line_count=10,
        )
        assert result.tokens_per_line == 10.0
    
    def test_tokens_per_line_zero_lines(self):
        """Test tokens per line with zero lines."""
        result = TokenResult(
            token_count=100,
            encoding_name="cl100k_base",
            char_count=400,
            line_count=0,
        )
        assert result.tokens_per_line == 0.0
    
    def test_chars_per_token_calculation(self):
        """Test characters per token calculation."""
        result = TokenResult(
            token_count=100,
            encoding_name="cl100k_base",
            char_count=400,
            line_count=10,
        )
        assert result.chars_per_token == 4.0
    
    def test_chars_per_token_zero_tokens(self):
        """Test characters per token with zero tokens."""
        result = TokenResult(
            token_count=0,
            encoding_name="cl100k_base",
            char_count=400,
            line_count=10,
        )
        assert result.chars_per_token == 0.0


class TestTokenCounter:
    """Tests for TokenCounter class."""
    
    def test_default_encoding(self):
        """Test default encoding is set correctly."""
        counter = TokenCounter()
        assert counter.encoding_name == DEFAULT_ENCODING
    
    def test_custom_encoding(self):
        """Test custom encoding is respected."""
        counter = TokenCounter("cl100k_base")
        assert counter.encoding_name == "cl100k_base"
    
    def test_model_name_mapping(self):
        """Test model name to encoding mapping."""
        counter = TokenCounter("gpt-4")
        assert counter.encoding_name == "cl100k_base"
    
    def test_invalid_encoding_fallback(self):
        """Test fallback for invalid encoding."""
        counter = TokenCounter("invalid_encoding_name")
        assert counter.encoding_name == DEFAULT_ENCODING
    
    def test_count_simple_text(self):
        """Test counting tokens in simple text."""
        counter = TokenCounter()
        result = counter.count("Hello, world!")
        
        assert result.token_count > 0
        assert result.char_count == 13
        assert result.line_count == 1
        assert result.encoding_name == DEFAULT_ENCODING
    
    def test_count_multiline_text(self):
        """Test counting tokens in multiline text."""
        counter = TokenCounter()
        text = "Line 1\nLine 2\nLine 3"
        result = counter.count(text)
        
        assert result.token_count > 0
        assert result.line_count == 3
    
    def test_count_empty_string(self):
        """Test counting tokens in empty string."""
        counter = TokenCounter()
        result = counter.count("")
        
        assert result.token_count == 0
        assert result.char_count == 0
        assert result.line_count == 1  # Empty string splits to ['']
    
    def test_count_unicode(self):
        """Test counting tokens in Unicode text."""
        counter = TokenCounter()
        result = counter.count("こんにちは世界")
        
        assert result.token_count > 0
        assert result.char_count == 7
    
    def test_count_file(self):
        """Test counting tokens from a file."""
        counter = TokenCounter()
        
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False
        ) as f:
            f.write("Test content\nwith multiple lines")
            temp_path = f.name
        
        try:
            result = counter.count_file(temp_path)
            assert result is not None
            assert result.token_count > 0
            assert result.line_count == 2
        finally:
            os.unlink(temp_path)
    
    def test_count_file_not_found(self):
        """Test counting tokens from non-existent file."""
        counter = TokenCounter()
        result = counter.count_file("/nonexistent/path/file.txt")
        assert result is None
    
    def test_list_encodings(self):
        """Test listing available encodings."""
        encodings = TokenCounter.list_encodings()
        assert len(encodings) > 0
        assert "cl100k_base" in encodings
        assert "gpt-4" in encodings


class TestTokenCounterConsistency:
    """Tests for token counting consistency."""
    
    def test_same_content_same_count(self):
        """Test that same content produces same token count."""
        counter = TokenCounter()
        text = "def hello_world():\n    print('Hello, World!')"
        
        result1 = counter.count(text)
        result2 = counter.count(text)
        
        assert result1.token_count == result2.token_count
    
    def test_code_token_estimation(self):
        """Test token estimation for typical code."""
        counter = TokenCounter()
        
        # Python code sample
        code = '''
def calculate_sum(numbers: list[int]) -> int:
    """Calculate the sum of a list of numbers."""
    total = 0
    for num in numbers:
        total += num
    return total
'''
        result = counter.count(code)
        
        # Code typically has ~4 chars per token
        expected_range = (len(code) / 6, len(code) / 2)
        assert expected_range[0] < result.token_count < expected_range[1]
