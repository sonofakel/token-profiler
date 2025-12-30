"""Parse and validate .rooignore and .gitignore patterns."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pathspec


@dataclass
class IgnorePattern:
    """Represents a single ignore pattern with metadata."""
    
    pattern: str
    source_file: str
    line_number: int
    is_negation: bool = False
    match_count: int = 0
    
    def __post_init__(self):
        self.is_negation = self.pattern.startswith("!")


@dataclass
class IgnoreValidationResult:
    """Result of validating ignore patterns against actual files."""
    
    pattern: IgnorePattern
    matched_files: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    
    @property
    def is_effective(self) -> bool:
        """Whether this pattern matches any files."""
        return len(self.matched_files) > 0
    
    @property
    def has_issues(self) -> bool:
        """Whether there are any issues with this pattern."""
        return len(self.issues) > 0


class IgnorePatternMatcher:
    """Parse and match ignore patterns from .rooignore and .gitignore files."""
    
    # Files to look for, in priority order
    IGNORE_FILES = [".rooignore", ".gitignore"]
    
    def __init__(self, root_path: str):
        """
        Initialize the ignore pattern matcher.
        
        Args:
            root_path: Root directory to search for ignore files.
        """
        self.root_path = Path(root_path).resolve()
        self.patterns: list[IgnorePattern] = []
        self._pathspec: Optional[pathspec.PathSpec] = None
        self._load_patterns()
    
    def _load_patterns(self) -> None:
        """Load patterns from ignore files."""
        all_patterns = []
        
        for ignore_file in self.IGNORE_FILES:
            ignore_path = self.root_path / ignore_file
            if ignore_path.exists():
                patterns = self._parse_ignore_file(ignore_path)
                self.patterns.extend(patterns)
                all_patterns.extend(p.pattern for p in patterns)
        
        # Create pathspec matcher if we have patterns
        if all_patterns:
            self._pathspec = pathspec.PathSpec.from_lines(
                pathspec.patterns.GitWildMatchPattern,
                all_patterns
            )
    
    def _parse_ignore_file(self, file_path: Path) -> list[IgnorePattern]:
        """
        Parse an ignore file and extract patterns.
        
        Args:
            file_path: Path to the ignore file.
            
        Returns:
            List of IgnorePattern objects.
        """
        patterns = []
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, start=1):
                    # Strip whitespace
                    line = line.strip()
                    
                    # Skip empty lines and comments
                    if not line or line.startswith("#"):
                        continue
                    
                    patterns.append(IgnorePattern(
                        pattern=line,
                        source_file=str(file_path.name),
                        line_number=line_num,
                    ))
        except (OSError, IOError):
            pass
        
        return patterns
    
    def is_ignored(self, file_path: str) -> bool:
        """
        Check if a file path should be ignored.
        
        Args:
            file_path: Path relative to root_path.
            
        Returns:
            True if the file should be ignored.
        """
        if self._pathspec is None:
            return False
        
        # Normalize path separators
        normalized_path = file_path.replace(os.sep, "/")
        return self._pathspec.match_file(normalized_path)
    
    def get_matching_pattern(self, file_path: str) -> Optional[IgnorePattern]:
        """
        Get the pattern that matches a given file path.
        
        Args:
            file_path: Path relative to root_path.
            
        Returns:
            The matching IgnorePattern, or None if not ignored.
        """
        if not self.is_ignored(file_path):
            return None
        
        normalized_path = file_path.replace(os.sep, "/")
        
        # Find the matching pattern (last one wins in gitignore semantics)
        matching_pattern = None
        for pattern in self.patterns:
            try:
                spec = pathspec.PathSpec.from_lines(
                    pathspec.patterns.GitWildMatchPattern,
                    [pattern.pattern]
                )
                if spec.match_file(normalized_path):
                    matching_pattern = pattern
            except Exception:
                continue
        
        return matching_pattern
    
    def validate_patterns(self, all_files: list[str]) -> list[IgnoreValidationResult]:
        """
        Validate all patterns against actual files in the project.
        
        Args:
            all_files: List of all file paths relative to root_path.
            
        Returns:
            List of validation results for each pattern.
        """
        results = []
        
        for pattern in self.patterns:
            result = IgnoreValidationResult(pattern=pattern)
            
            try:
                spec = pathspec.PathSpec.from_lines(
                    pathspec.patterns.GitWildMatchPattern,
                    [pattern.pattern]
                )
                
                # Find all files matching this pattern
                for file_path in all_files:
                    normalized_path = file_path.replace(os.sep, "/")
                    if spec.match_file(normalized_path):
                        result.matched_files.append(file_path)
                        pattern.match_count += 1
                
                # Check for common issues
                self._check_pattern_issues(pattern, result, all_files)
                
            except Exception as e:
                result.issues.append(f"Invalid pattern syntax: {e}")
            
            results.append(result)
        
        return results
    
    def _check_pattern_issues(
        self, 
        pattern: IgnorePattern, 
        result: IgnoreValidationResult,
        all_files: list[str]
    ) -> None:
        """Check for common issues with a pattern."""
        p = pattern.pattern
        
        # Check if pattern matches nothing
        if len(result.matched_files) == 0:
            # Check if it might be a typo or misconfiguration
            if "/" not in p and not p.startswith("*"):
                # Might be missing directory slash
                result.issues.append(
                    f'Pattern "{p}" matches 0 files. '
                    f'Try "{p}/" for directories or "*{p}" for partial matches.'
                )
            else:
                result.issues.append(
                    f'Pattern "{p}" matches 0 files (possibly unused or incorrect path).'
                )
        
        # Check for patterns that might not work as expected
        if p.endswith("*") and not p.endswith("/*") and not p.endswith("**"):
            result.issues.append(
                f'Pattern "{p}" might not match nested files. '
                f'Consider using "**/{p}" for recursive matching.'
            )
        
        # Check for missing leading slash issues
        if p.startswith("/") and len(result.matched_files) == 0:
            # Try without the leading slash
            test_pattern = p[1:]
            try:
                spec = pathspec.PathSpec.from_lines(
                    pathspec.patterns.GitWildMatchPattern,
                    [test_pattern]
                )
                matches = [f for f in all_files if spec.match_file(f.replace(os.sep, "/"))]
                if matches:
                    result.issues.append(
                        f'Pattern "{p}" with leading "/" only matches at root. '
                        f'Remove "/" to match in subdirectories too.'
                    )
            except Exception:
                pass
    
    def get_summary(self) -> dict:
        """Get a summary of loaded ignore patterns."""
        by_file = {}
        for pattern in self.patterns:
            if pattern.source_file not in by_file:
                by_file[pattern.source_file] = []
            by_file[pattern.source_file].append(pattern.pattern)
        
        return {
            "total_patterns": len(self.patterns),
            "patterns_by_file": by_file,
            "sources": list(by_file.keys()),
        }
