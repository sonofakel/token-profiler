"""File system traversal with ignore pattern support."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

from token_profiler.ignore import IgnorePatternMatcher


# Common binary file extensions
BINARY_EXTENSIONS = {
    # Images
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svg", ".tiff",
    # Fonts
    ".woff", ".woff2", ".eot", ".ttf", ".otf",
    # Archives
    ".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".xz",
    # Executables and libraries
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a",
    # Media
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".mkv", ".flac", ".ogg",
    # Documents (binary)
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    # Data files
    ".sqlite", ".db", ".pyc", ".pyo", ".class", ".jar",
    # Lock files and package binaries
    ".lock", ".whl",
    # Other
    ".DS_Store",
}

# Directories to always skip
ALWAYS_SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "*.egg-info",
}


@dataclass
class FileInfo:
    """Information about a scanned file."""
    
    path: str  # Relative path from root
    absolute_path: str
    size_bytes: int
    extension: str
    is_binary: bool = False
    is_ignored: bool = False
    ignored_by: Optional[str] = None  # Pattern that caused ignore


@dataclass
class ScanResult:
    """Result of scanning a directory."""
    
    root_path: str
    files: list[FileInfo] = field(default_factory=list)
    ignored_files: list[FileInfo] = field(default_factory=list)
    binary_files: list[FileInfo] = field(default_factory=list)
    skipped_dirs: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    
    @property
    def total_files(self) -> int:
        """Total number of files found (including ignored/binary)."""
        return len(self.files) + len(self.ignored_files) + len(self.binary_files)
    
    @property
    def processable_files(self) -> list[FileInfo]:
        """Files that can be processed (not ignored, not binary)."""
        return self.files
    
    def get_all_relative_paths(self) -> list[str]:
        """Get all relative file paths (including ignored/binary)."""
        all_files = self.files + self.ignored_files + self.binary_files
        return [f.path for f in all_files]


class FileScanner:
    """Scan directories for files, respecting ignore patterns."""
    
    def __init__(
        self,
        root_path: str,
        respect_ignore: bool = True,
        skip_binary: bool = True,
        skip_hidden: bool = True,
        max_file_size_mb: float = 10.0,
    ):
        """
        Initialize the file scanner.
        
        Args:
            root_path: Root directory to scan.
            respect_ignore: Whether to respect .rooignore/.gitignore patterns.
            skip_binary: Whether to skip binary files.
            skip_hidden: Whether to skip hidden files (starting with .).
            max_file_size_mb: Maximum file size to process in megabytes.
        """
        self.root_path = Path(root_path).resolve()
        self.respect_ignore = respect_ignore
        self.skip_binary = skip_binary
        self.skip_hidden = skip_hidden
        self.max_file_size_bytes = int(max_file_size_mb * 1024 * 1024)
        
        # Initialize ignore pattern matcher
        self.ignore_matcher: Optional[IgnorePatternMatcher] = None
        if respect_ignore:
            self.ignore_matcher = IgnorePatternMatcher(str(self.root_path))
    
    def scan(self) -> ScanResult:
        """
        Scan the root directory and return results.
        
        Returns:
            ScanResult containing categorized files.
        """
        result = ScanResult(root_path=str(self.root_path))
        
        for file_info in self._walk_directory():
            if file_info.is_binary:
                result.binary_files.append(file_info)
            elif file_info.is_ignored:
                result.ignored_files.append(file_info)
            else:
                result.files.append(file_info)
        
        return result
    
    def _walk_directory(self) -> Iterator[FileInfo]:
        """Walk the directory tree and yield FileInfo objects."""
        for dirpath, dirnames, filenames in os.walk(self.root_path):
            rel_dir = os.path.relpath(dirpath, self.root_path)
            if rel_dir == ".":
                rel_dir = ""
            
            # Filter out directories we should skip
            dirnames[:] = self._filter_dirs(dirnames, rel_dir)
            
            # Process files
            for filename in filenames:
                file_info = self._process_file(dirpath, filename, rel_dir)
                if file_info is not None:
                    yield file_info
    
    def _filter_dirs(self, dirnames: list[str], rel_dir: str) -> list[str]:
        """Filter directories to skip."""
        filtered = []
        
        for dirname in dirnames:
            # Skip hidden directories
            if self.skip_hidden and dirname.startswith("."):
                if dirname not in (".roo", ".vscode"):  # Allow some config dirs
                    continue
            
            # Check against always-skip list
            if dirname in ALWAYS_SKIP_DIRS:
                continue
            
            # Check ignore patterns
            if self.ignore_matcher is not None:
                dir_path = os.path.join(rel_dir, dirname) if rel_dir else dirname
                if self.ignore_matcher.is_ignored(dir_path + "/"):
                    continue
            
            filtered.append(dirname)
        
        return filtered
    
    def _process_file(
        self, 
        dirpath: str, 
        filename: str, 
        rel_dir: str
    ) -> Optional[FileInfo]:
        """Process a single file and return FileInfo."""
        # Skip hidden files
        if self.skip_hidden and filename.startswith("."):
            return None
        
        abs_path = os.path.join(dirpath, filename)
        rel_path = os.path.join(rel_dir, filename) if rel_dir else filename
        
        # Get file stats
        try:
            stat = os.stat(abs_path)
            size_bytes = stat.st_size
        except OSError:
            return None
        
        # Skip files that are too large
        if size_bytes > self.max_file_size_bytes:
            return None
        
        # Get extension
        _, ext = os.path.splitext(filename)
        ext = ext.lower()
        
        # Check if binary
        is_binary = self._is_binary(ext, abs_path)
        
        # Check if ignored
        is_ignored = False
        ignored_by = None
        if self.ignore_matcher is not None:
            is_ignored = self.ignore_matcher.is_ignored(rel_path)
            if is_ignored:
                pattern = self.ignore_matcher.get_matching_pattern(rel_path)
                if pattern:
                    ignored_by = pattern.pattern
        
        return FileInfo(
            path=rel_path,
            absolute_path=abs_path,
            size_bytes=size_bytes,
            extension=ext,
            is_binary=is_binary,
            is_ignored=is_ignored,
            ignored_by=ignored_by,
        )
    
    def _is_binary(self, extension: str, file_path: str) -> bool:
        """
        Check if a file is binary.
        
        Args:
            extension: File extension (lowercase, with dot).
            file_path: Absolute path to the file.
            
        Returns:
            True if the file appears to be binary.
        """
        # Check extension first (fast)
        if extension in BINARY_EXTENSIONS:
            return True
        
        # For unknown extensions, check file content
        if not extension or extension not in self._get_text_extensions():
            try:
                with open(file_path, "rb") as f:
                    chunk = f.read(8192)
                    # Check for null bytes (common in binary files)
                    if b"\x00" in chunk:
                        return True
            except (OSError, IOError):
                return True
        
        return False
    
    def _get_text_extensions(self) -> set[str]:
        """Get set of known text file extensions."""
        return {
            ".txt", ".md", ".rst", ".json", ".yaml", ".yml", ".toml", ".ini",
            ".py", ".js", ".ts", ".jsx", ".tsx", ".vue", ".svelte",
            ".java", ".kt", ".scala", ".go", ".rs", ".c", ".cpp", ".h", ".hpp",
            ".rb", ".php", ".pl", ".pm", ".sh", ".bash", ".zsh", ".fish",
            ".html", ".htm", ".css", ".scss", ".sass", ".less",
            ".xml", ".xsl", ".xslt", ".svg",
            ".sql", ".graphql", ".gql",
            ".r", ".R", ".jl", ".lua", ".vim", ".el",
            ".dockerfile", ".makefile", ".cmake",
            ".gitignore", ".gitattributes", ".editorconfig",
            ".env", ".envrc",
        }
    
    def get_ignore_matcher(self) -> Optional[IgnorePatternMatcher]:
        """Get the ignore pattern matcher if available."""
        return self.ignore_matcher
