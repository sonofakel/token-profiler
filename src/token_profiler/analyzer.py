"""Main analyzer that orchestrates token profiling."""

import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from token_profiler.tokenizer import TokenCounter, TokenResult
from token_profiler.scanner import FileScanner, ScanResult, FileInfo
from token_profiler.ignore import IgnorePatternMatcher
from token_profiler.reporter import (
    ProfileReport,
    FileTokenInfo,
    DirectoryTokenInfo,
    IgnorePatternReport,
)


@dataclass
class AnalysisOptions:
    """Options for token analysis."""
    
    encoding: str = "cl100k_base"
    respect_ignore: bool = True
    skip_binary: bool = True
    skip_hidden: bool = True
    max_file_size_mb: float = 10.0
    include_directories: bool = True


@dataclass
class FileAnalysisResult:
    """Result of analyzing a single file."""
    
    file_info: FileInfo
    token_result: Optional[TokenResult] = None
    error: Optional[str] = None
    
    @property
    def success(self) -> bool:
        return self.token_result is not None and self.error is None


class TokenAnalyzer:
    """Analyze token consumption across a project."""
    
    def __init__(self, root_path: str, options: Optional[AnalysisOptions] = None):
        """
        Initialize the token analyzer.
        
        Args:
            root_path: Root directory to analyze.
            options: Analysis options.
        """
        self.root_path = Path(root_path).resolve()
        self.options = options or AnalysisOptions()
        
        self._token_counter = TokenCounter(self.options.encoding)
        self._scanner = FileScanner(
            str(self.root_path),
            respect_ignore=self.options.respect_ignore,
            skip_binary=self.options.skip_binary,
            skip_hidden=self.options.skip_hidden,
            max_file_size_mb=self.options.max_file_size_mb,
        )
    
    def analyze(self) -> ProfileReport:
        """
        Perform full token analysis on the project.
        
        Returns:
            ProfileReport with complete analysis results.
        """
        # Scan files
        scan_result = self._scanner.scan()
        
        # Analyze each file
        file_results = []
        for file_info in scan_result.processable_files:
            result = self._analyze_file(file_info)
            if result.success:
                file_results.append(result)
        
        # Build report
        return self._build_report(scan_result, file_results)
    
    def _analyze_file(self, file_info: FileInfo) -> FileAnalysisResult:
        """Analyze a single file for token consumption."""
        try:
            token_result = self._token_counter.count_file(file_info.absolute_path)
            return FileAnalysisResult(
                file_info=file_info,
                token_result=token_result,
            )
        except Exception as e:
            return FileAnalysisResult(
                file_info=file_info,
                error=str(e),
            )
    
    def _build_report(
        self, 
        scan_result: ScanResult, 
        file_results: list[FileAnalysisResult]
    ) -> ProfileReport:
        """Build the complete profile report."""
        # Calculate totals
        total_tokens = sum(
            r.token_result.token_count 
            for r in file_results 
            if r.token_result
        )
        total_lines = sum(
            r.token_result.line_count 
            for r in file_results 
            if r.token_result
        )
        
        # Build file infos sorted by token count
        file_infos = []
        for result in file_results:
            if result.token_result:
                tr = result.token_result
                percentage = (
                    (tr.token_count / total_tokens * 100) 
                    if total_tokens > 0 
                    else 0
                )
                file_infos.append(FileTokenInfo(
                    path=result.file_info.path,
                    tokens=tr.token_count,
                    lines=tr.line_count,
                    chars=tr.char_count,
                    percentage=percentage,
                    tokens_per_line=tr.tokens_per_line,
                ))
        
        # Sort by tokens descending
        file_infos.sort(key=lambda x: x.tokens, reverse=True)
        
        # Build directory summary
        directory_infos = []
        if self.options.include_directories:
            directory_infos = self._aggregate_by_directory(file_infos, total_tokens)
        
        # Build ignore pattern reports
        ignore_reports = self._build_ignore_reports(scan_result)
        
        return ProfileReport(
            root_path=str(self.root_path),
            total_tokens=total_tokens,
            total_files=len(file_results),
            total_lines=total_lines,
            encoding=self.options.encoding,
            files=file_infos,
            directories=directory_infos,
            ignored_count=len(scan_result.ignored_files),
            binary_count=len(scan_result.binary_files),
            ignore_patterns=ignore_reports,
        )
    
    def _aggregate_by_directory(
        self, 
        file_infos: list[FileTokenInfo],
        total_tokens: int,
    ) -> list[DirectoryTokenInfo]:
        """Aggregate token counts by directory."""
        dir_tokens: dict[str, int] = defaultdict(int)
        dir_files: dict[str, int] = defaultdict(int)
        
        for fi in file_infos:
            # Get directory path
            dir_path = os.path.dirname(fi.path)
            
            # Add to this directory and all parent directories
            current = dir_path
            while True:
                dir_tokens[current] += fi.tokens
                dir_files[current] += 1
                
                if not current:
                    break
                parent = os.path.dirname(current)
                if parent == current:
                    break
                current = parent
        
        # Build directory infos
        dir_infos = []
        for dir_path, tokens in dir_tokens.items():
            percentage = (tokens / total_tokens * 100) if total_tokens > 0 else 0
            dir_infos.append(DirectoryTokenInfo(
                path=dir_path,
                tokens=tokens,
                file_count=dir_files[dir_path],
                percentage=percentage,
            ))
        
        # Sort by tokens descending
        dir_infos.sort(key=lambda x: x.tokens, reverse=True)
        
        return dir_infos
    
    def _build_ignore_reports(self, scan_result: ScanResult) -> list[IgnorePatternReport]:
        """Build reports for each ignore pattern."""
        ignore_matcher = self._scanner.get_ignore_matcher()
        if ignore_matcher is None:
            return []
        
        # Get all files for validation
        all_files = scan_result.get_all_relative_paths()
        
        # Validate patterns
        validation_results = ignore_matcher.validate_patterns(all_files)
        
        reports = []
        for result in validation_results:
            pattern = result.pattern
            
            # Determine status
            if result.has_issues:
                status = "warning"
            elif result.is_effective:
                status = "effective"
            else:
                status = "unused"
            
            reports.append(IgnorePatternReport(
                pattern=pattern.pattern,
                source_file=pattern.source_file,
                match_count=len(result.matched_files),
                status=status,
                issues=result.issues,
            ))
        
        return reports
    
    def get_quick_stats(self) -> dict:
        """
        Get quick statistics without full analysis.
        
        Returns:
            Dictionary with file counts and estimated complexity.
        """
        scan_result = self._scanner.scan()
        
        total_size = sum(f.size_bytes for f in scan_result.files)
        
        return {
            "root_path": str(self.root_path),
            "processable_files": len(scan_result.files),
            "ignored_files": len(scan_result.ignored_files),
            "binary_files": len(scan_result.binary_files),
            "total_size_bytes": total_size,
            "total_size_mb": total_size / (1024 * 1024),
            "estimated_tokens": int(total_size / 4),  # Rough estimate
        }
