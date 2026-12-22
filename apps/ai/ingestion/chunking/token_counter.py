"""Token counting utilities using tiktoken."""
import tiktoken
from typing import Optional
from utils import logger


class TokenCounter:
    """Token counter for text using tiktoken."""
    
    def __init__(self, model: str = "cl100k_base"):
        """
        Initialize token counter.
        
        Args:
            model: Encoding model name (cl100k_base for GPT-4, GPT-3.5)
        """
        try:
            self.encoding = tiktoken.get_encoding(model)
            self.model = model
            logger.info("Token counter initialized", model=model)
        except Exception as e:
            logger.error("Failed to initialize token counter", error=str(e))
            raise
    
    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text.
        
        Args:
            text: Text to count tokens
            
        Returns:
            Number of tokens
        """
        if not text:
            return 0
        
        try:
            tokens = self.encoding.encode(text)
            return len(tokens)
        except Exception as e:
            logger.error("Failed to count tokens", error=str(e))
            # Fallback: rough estimation
            return len(text.split()) * 1.3  # Average 1.3 tokens per word
    
    def truncate_to_tokens(self, text: str, max_tokens: int) -> str:
        """
        Truncate text to maximum number of tokens.
        
        Args:
            text: Text to truncate
            max_tokens: Maximum number of tokens
            
        Returns:
            Truncated text
        """
        if not text:
            return text
        
        try:
            tokens = self.encoding.encode(text)
            
            if len(tokens) <= max_tokens:
                return text
            
            # Truncate tokens
            truncated_tokens = tokens[:max_tokens]
            
            # Decode back to text
            return self.encoding.decode(truncated_tokens)
        
        except Exception as e:
            logger.error("Failed to truncate text", error=str(e))
            return text
    
    def split_by_tokens(self, text: str, chunk_size: int, overlap: int = 0) -> list:
        """
        Split text into chunks by token count.
        
        Args:
            text: Text to split
            chunk_size: Maximum tokens per chunk
            overlap: Overlap tokens between chunks
            
        Returns:
            List of text chunks
        """
        if not text:
            return []
        
        try:
            tokens = self.encoding.encode(text)
            
            if len(tokens) <= chunk_size:
                return [text]
            
            chunks = []
            start = 0
            
            while start < len(tokens):
                end = start + chunk_size
                chunk_tokens = tokens[start:end]
                
                # Decode to text
                chunk_text = self.encoding.decode(chunk_tokens)
                chunks.append(chunk_text)
                
                # Move start with overlap
                start = end - overlap
                
                if start >= len(tokens):
                    break
            
            return chunks
        
        except Exception as e:
            logger.error("Failed to split text by tokens", error=str(e))
            return [text]


# Global instance
token_counter = TokenCounter()
