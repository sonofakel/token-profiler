"""Generate reports in various formats (console, JSON, CSV)."""

import csv
import json
import io
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Optional

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text


class OutputFormat(Enum):
    """Available output formats."""
    
    TABLE = "table"
    JSON = "json"
    CSV = "csv"


@dataclass
class FileTokenInfo:
    """Token information for a single file."""
    
    path: str
    tokens: int
    lines: int
    chars: int
    percentage: float
    tokens_per_line: float
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DirectoryTokenInfo:
    """Aggregated token information for a directory."""
    
    path: str
    tokens: int
    file_count: int
    percentage: float
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class IgnorePatternReport:
    """Report on an ignore pattern's effectiveness."""
    
    pattern: str
    source_file: str
    match_count: int
    status: str  # "effective", "unused", "warning"
    issues: list[str]
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ProfileReport:
    """Complete token profile report."""
    
    root_path: str
    total_tokens: int
    total_files: int
    total_lines: int
    encoding: str
    files: list[FileTokenInfo]
    directories: list[DirectoryTokenInfo]
    ignored_count: int
    binary_count: int
    ignore_patterns: list[IgnorePatternReport]
    
    def to_dict(self) -> dict:
        return {
            "root_path": self.root_path,
            "total_tokens": self.total_tokens,
            "total_files": self.total_files,
            "total_lines": self.total_lines,
            "encoding": self.encoding,
            "files": [f.to_dict() for f in self.files],
            "directories": [d.to_dict() for d in self.directories],
            "ignored_count": self.ignored_count,
            "binary_count": self.binary_count,
            "ignore_patterns": [p.to_dict() for p in self.ignore_patterns],
        }


class Reporter:
    """Generate and output profile reports in various formats."""
    
    def __init__(self, format: OutputFormat = OutputFormat.TABLE):
        """
        Initialize the reporter.
        
        Args:
            format: Output format to use.
        """
        self.format = format
        self.console = Console()
    
    def generate(
        self,
        report: ProfileReport,
        top_n: Optional[int] = None,
        show_ignored: bool = False,
        validate_ignore: bool = False,
    ) -> str:
        """
        Generate the report output.
        
        Args:
            report: The profile report to format.
            top_n: Only show top N files (None for all).
            show_ignored: Whether to show ignored files section.
            validate_ignore: Whether to show ignore pattern validation.
            
        Returns:
            Formatted report string.
        """
        if self.format == OutputFormat.JSON:
            return self._generate_json(report, top_n, show_ignored, validate_ignore)
        elif self.format == OutputFormat.CSV:
            return self._generate_csv(report, top_n)
        else:
            return self._generate_table(report, top_n, show_ignored, validate_ignore)
    
    def print(
        self,
        report: ProfileReport,
        top_n: Optional[int] = None,
        show_ignored: bool = False,
        validate_ignore: bool = False,
    ) -> None:
        """
        Print the report to the console.
        
        Args:
            report: The profile report to format.
            top_n: Only show top N files (None for all).
            show_ignored: Whether to show ignored files section.
            validate_ignore: Whether to show ignore pattern validation.
        """
        if self.format == OutputFormat.TABLE:
            self._print_table(report, top_n, show_ignored, validate_ignore)
        else:
            output = self.generate(report, top_n, show_ignored, validate_ignore)
            print(output)
    
    def _generate_json(
        self, 
        report: ProfileReport, 
        top_n: Optional[int],
        show_ignored: bool,
        validate_ignore: bool,
    ) -> str:
        """Generate JSON output."""
        data = report.to_dict()
        
        # Apply top_n filter
        if top_n is not None:
            data["files"] = data["files"][:top_n]
        
        # Remove sections if not requested
        if not validate_ignore:
            data.pop("ignore_patterns", None)
        
        return json.dumps(data, indent=2)
    
    def _generate_csv(
        self, 
        report: ProfileReport, 
        top_n: Optional[int],
    ) -> str:
        """Generate CSV output."""
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow([
            "File", "Tokens", "Lines", "Characters", 
            "Percentage", "Tokens/Line"
        ])
        
        # Data
        files = report.files[:top_n] if top_n else report.files
        for f in files:
            writer.writerow([
                f.path,
                f.tokens,
                f.lines,
                f.chars,
                f"{f.percentage:.2f}%",
                f"{f.tokens_per_line:.1f}",
            ])
        
        return output.getvalue()
    
    def _generate_table(
        self, 
        report: ProfileReport, 
        top_n: Optional[int],
        show_ignored: bool,
        validate_ignore: bool,
    ) -> str:
        """Generate table output as string."""
        # Use console to capture output
        string_io = io.StringIO()
        console = Console(file=string_io, force_terminal=True)
        
        self._render_table_to_console(
            console, report, top_n, show_ignored, validate_ignore
        )
        
        return string_io.getvalue()
    
    def _print_table(
        self,
        report: ProfileReport,
        top_n: Optional[int],
        show_ignored: bool,
        validate_ignore: bool,
    ) -> None:
        """Print table directly to console."""
        self._render_table_to_console(
            self.console, report, top_n, show_ignored, validate_ignore
        )
    
    def _render_table_to_console(
        self,
        console: Console,
        report: ProfileReport,
        top_n: Optional[int],
        show_ignored: bool,
        validate_ignore: bool,
    ) -> None:
        """Render the table report to a console."""
        # Header
        console.print()
        header = Text("Token Profile Report", style="bold blue")
        console.print(Panel(header, subtitle=report.root_path))
        console.print()
        
        # Summary
        console.print(f"[bold]Total Tokens:[/] {report.total_tokens:,}")
        console.print(f"[bold]Total Files:[/] {report.total_files:,}")
        console.print(f"[bold]Total Lines:[/] {report.total_lines:,}")
        console.print(f"[bold]Encoding:[/] {report.encoding}")
        console.print(f"[bold]Ignored Files:[/] {report.ignored_count:,}")
        console.print(f"[bold]Binary Files:[/] {report.binary_count:,}")
        console.print()
        
        # Files table
        files = report.files[:top_n] if top_n else report.files
        title = f"Top {len(files)} Files by Token Count" if top_n else "Files by Token Count"
        
        file_table = Table(title=title, show_header=True, header_style="bold magenta")
        file_table.add_column("#", style="dim", width=4)
        file_table.add_column("File", style="cyan", no_wrap=False)
        file_table.add_column("Tokens", justify="right", style="green")
        file_table.add_column("% Total", justify="right")
        file_table.add_column("Lines", justify="right", style="dim")
        file_table.add_column("Tok/Line", justify="right", style="dim")
        
        for i, f in enumerate(files, 1):
            file_table.add_row(
                str(i),
                f.path,
                f"{f.tokens:,}",
                f"{f.percentage:.1f}%",
                f"{f.lines:,}",
                f"{f.tokens_per_line:.1f}",
            )
        
        console.print(file_table)
        console.print()
        
        # Directory summary
        if report.directories:
            dir_table = Table(
                title="Directory Summary", 
                show_header=True, 
                header_style="bold magenta"
            )
            dir_table.add_column("Directory", style="cyan")
            dir_table.add_column("Tokens", justify="right", style="green")
            dir_table.add_column("Files", justify="right")
            dir_table.add_column("% Total", justify="right")
            
            for d in report.directories[:10]:  # Top 10 directories
                dir_table.add_row(
                    d.path or "(root)",
                    f"{d.tokens:,}",
                    str(d.file_count),
                    f"{d.percentage:.1f}%",
                )
            
            console.print(dir_table)
            console.print()
        
        # Ignore pattern validation
        if validate_ignore and report.ignore_patterns:
            ignore_table = Table(
                title=".rooignore/.gitignore Analysis",
                show_header=True,
                header_style="bold magenta",
            )
            ignore_table.add_column("Status", width=6)
            ignore_table.add_column("Pattern", style="cyan")
            ignore_table.add_column("Matches", justify="right")
            ignore_table.add_column("Source", style="dim")
            ignore_table.add_column("Issues", style="yellow", no_wrap=False)
            
            for p in report.ignore_patterns:
                status_icon = self._get_status_icon(p.status)
                issues_text = "; ".join(p.issues) if p.issues else "-"
                
                ignore_table.add_row(
                    status_icon,
                    p.pattern,
                    str(p.match_count),
                    p.source_file,
                    issues_text[:80] + "..." if len(issues_text) > 80 else issues_text,
                )
            
            console.print(ignore_table)
            console.print()
    
    def _get_status_icon(self, status: str) -> str:
        """Get status icon for ignore pattern."""
        if status == "effective":
            return "[green]✓[/]"
        elif status == "unused":
            return "[yellow]⚠[/]"
        else:
            return "[red]✗[/]"
