"""Command-line interface for Token Profiler."""

import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console

from token_profiler import __version__
from token_profiler.analyzer import TokenAnalyzer, AnalysisOptions
from token_profiler.reporter import Reporter, OutputFormat


console = Console()


def validate_path(ctx, param, value):
    """Validate that the path exists and is a directory."""
    path = Path(value).resolve()
    if not path.exists():
        raise click.BadParameter(f"Path does not exist: {value}")
    if not path.is_dir():
        raise click.BadParameter(f"Path is not a directory: {value}")
    return str(path)


@click.command()
@click.argument("path", default=".", callback=validate_path)
@click.option(
    "-o", "--output",
    type=click.Choice(["table", "json", "csv"]),
    default="table",
    help="Output format (default: table)",
)
@click.option(
    "-n", "--top",
    type=int,
    default=None,
    help="Show only top N files by token count",
)
@click.option(
    "-e", "--encoding",
    type=str,
    default="cl100k_base",
    help="Tokenizer encoding (default: cl100k_base for GPT-4/Claude)",
)
@click.option(
    "--validate-ignore",
    is_flag=True,
    default=False,
    help="Validate and analyze .rooignore/.gitignore patterns",
)
@click.option(
    "--show-ignored",
    is_flag=True,
    default=False,
    help="Show files that are being ignored",
)
@click.option(
    "--no-ignore",
    is_flag=True,
    default=False,
    help="Don't respect .rooignore/.gitignore patterns",
)
@click.option(
    "--include-binary",
    is_flag=True,
    default=False,
    help="Include binary files in analysis",
)
@click.option(
    "--include-hidden",
    is_flag=True,
    default=False,
    help="Include hidden files in analysis",
)
@click.option(
    "--max-size",
    type=float,
    default=10.0,
    help="Maximum file size in MB to analyze (default: 10)",
)
@click.option(
    "--quick",
    is_flag=True,
    default=False,
    help="Quick stats without full token analysis",
)
@click.version_option(version=__version__)
def main(
    path: str,
    output: str,
    top: Optional[int],
    encoding: str,
    validate_ignore: bool,
    show_ignored: bool,
    no_ignore: bool,
    include_binary: bool,
    include_hidden: bool,
    max_size: float,
    quick: bool,
) -> None:
    """
    Analyze token consumption for AI coding assistants.
    
    TOKEN-PROFILER helps you understand which files consume the most
    context tokens when working with AI coding tools like Roo Code,
    Cursor, or GitHub Copilot.
    
    Examples:
    
    \b
        # Analyze current directory
        token-profiler
    
    \b
        # Show top 20 files as JSON
        token-profiler /path/to/project --top 20 --output json
    
    \b
        # Debug .rooignore configuration
        token-profiler . --validate-ignore
    
    \b
        # Quick file count without full analysis
        token-profiler . --quick
    """
    try:
        # Configure analysis options
        options = AnalysisOptions(
            encoding=encoding,
            respect_ignore=not no_ignore,
            skip_binary=not include_binary,
            skip_hidden=not include_hidden,
            max_file_size_mb=max_size,
        )
        
        # Create analyzer
        analyzer = TokenAnalyzer(path, options)
        
        # Quick stats mode
        if quick:
            stats = analyzer.get_quick_stats()
            _print_quick_stats(stats, output)
            return
        
        # Full analysis
        with console.status("[bold green]Analyzing files...") as status:
            report = analyzer.analyze()
        
        # Output format
        output_format = OutputFormat(output)
        reporter = Reporter(output_format)
        
        # Print report
        reporter.print(
            report,
            top_n=top,
            show_ignored=show_ignored,
            validate_ignore=validate_ignore,
        )
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Analysis interrupted.[/]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error:[/] {e}")
        sys.exit(1)


def _print_quick_stats(stats: dict, output_format: str) -> None:
    """Print quick statistics."""
    if output_format == "json":
        import json
        print(json.dumps(stats, indent=2))
    else:
        console.print()
        console.print("[bold]Quick Statistics[/]")
        console.print(f"  Root: {stats['root_path']}")
        console.print(f"  Processable files: {stats['processable_files']:,}")
        console.print(f"  Ignored files: {stats['ignored_files']:,}")
        console.print(f"  Binary files: {stats['binary_files']:,}")
        console.print(f"  Total size: {stats['total_size_mb']:.2f} MB")
        console.print(f"  Estimated tokens: ~{stats['estimated_tokens']:,}")
        console.print()


if __name__ == "__main__":
    main()
