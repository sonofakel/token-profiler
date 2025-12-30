"""Tests for the file scanner module."""

import tempfile
import os
import pytest

from token_profiler.scanner import FileScanner, FileInfo, ScanResult


class TestFileInfo:
    """Tests for FileInfo dataclass."""
    
    def test_file_info_creation(self):
        """Test FileInfo creation with basic attributes."""
        info = FileInfo(
            path="src/main.py",
            absolute_path="/project/src/main.py",
            size_bytes=1024,
            extension=".py",
        )
        
        assert info.path == "src/main.py"
        assert info.extension == ".py"
        assert not info.is_binary
        assert not info.is_ignored


class TestScanResult:
    """Tests for ScanResult dataclass."""
    
    def test_total_files(self):
        """Test total_files property."""
        result = ScanResult(
            root_path="/project",
            files=[
                FileInfo("a.py", "/a.py", 100, ".py"),
                FileInfo("b.py", "/b.py", 100, ".py"),
            ],
            ignored_files=[
                FileInfo("c.log", "/c.log", 100, ".log", is_ignored=True),
            ],
            binary_files=[
                FileInfo("d.png", "/d.png", 100, ".png", is_binary=True),
            ],
        )
        
        assert result.total_files == 4
    
    def test_processable_files(self):
        """Test processable_files property."""
        result = ScanResult(
            root_path="/project",
            files=[
                FileInfo("a.py", "/a.py", 100, ".py"),
                FileInfo("b.py", "/b.py", 100, ".py"),
            ],
            ignored_files=[
                FileInfo("c.log", "/c.log", 100, ".log", is_ignored=True),
            ],
        )
        
        assert len(result.processable_files) == 2


class TestFileScanner:
    """Tests for FileScanner class."""
    
    @pytest.fixture
    def project_dir(self):
        """Create a test project directory structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create directories
            os.makedirs(os.path.join(tmpdir, "src"))
            os.makedirs(os.path.join(tmpdir, "tests"))
            os.makedirs(os.path.join(tmpdir, "build"))
            os.makedirs(os.path.join(tmpdir, ".git"))
            
            # Create .gitignore
            with open(os.path.join(tmpdir, ".gitignore"), "w") as f:
                f.write("build/\n")
                f.write("*.log\n")
            
            # Create source files
            with open(os.path.join(tmpdir, "src", "main.py"), "w") as f:
                f.write("def main():\n    print('hello')\n")
            
            with open(os.path.join(tmpdir, "src", "utils.py"), "w") as f:
                f.write("def helper():\n    pass\n")
            
            with open(os.path.join(tmpdir, "tests", "test_main.py"), "w") as f:
                f.write("def test_main():\n    assert True\n")
            
            # Create files that should be ignored
            with open(os.path.join(tmpdir, "debug.log"), "w") as f:
                f.write("log content")
            
            with open(os.path.join(tmpdir, "build", "output.js"), "w") as f:
                f.write("compiled code")
            
            # Create a binary file (simulated with null bytes)
            with open(os.path.join(tmpdir, "image.png"), "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
            
            yield tmpdir
    
    def test_scan_finds_python_files(self, project_dir):
        """Test that scanner finds Python files."""
        scanner = FileScanner(project_dir)
        result = scanner.scan()
        
        file_paths = [f.path for f in result.files]
        
        assert "src/main.py" in file_paths
        assert "src/utils.py" in file_paths
        assert "tests/test_main.py" in file_paths
    
    def test_scan_respects_gitignore(self, project_dir):
        """Test that scanner respects .gitignore patterns."""
        scanner = FileScanner(project_dir, respect_ignore=True)
        result = scanner.scan()
        
        # Check ignored files
        ignored_paths = [f.path for f in result.ignored_files]
        assert "debug.log" in ignored_paths
        
        # Check that build directory is skipped
        file_paths = [f.path for f in result.files]
        assert "build/output.js" not in file_paths
    
    def test_scan_skips_git_directory(self, project_dir):
        """Test that .git directory is always skipped."""
        scanner = FileScanner(project_dir, skip_hidden=True)
        result = scanner.scan()
        
        all_paths = result.get_all_relative_paths()
        git_files = [p for p in all_paths if ".git" in p]
        
        assert len(git_files) == 0
    
    def test_scan_detects_binary_files(self, project_dir):
        """Test that binary files are detected."""
        scanner = FileScanner(project_dir, skip_binary=True)
        result = scanner.scan()
        
        binary_paths = [f.path for f in result.binary_files]
        assert "image.png" in binary_paths
    
    def test_scan_no_ignore_mode(self, project_dir):
        """Test scanning without respecting ignore patterns."""
        scanner = FileScanner(project_dir, respect_ignore=False)
        result = scanner.scan()
        
        # Log file should be in regular files, not ignored
        file_paths = [f.path for f in result.files]
        # Note: it won't be in ignored_files because respect_ignore=False
        assert len(result.ignored_files) == 0
    
    def test_scan_max_file_size(self, project_dir):
        """Test maximum file size limit."""
        # Create a large file
        large_file_path = os.path.join(project_dir, "large.txt")
        with open(large_file_path, "w") as f:
            f.write("x" * (1024 * 1024 * 2))  # 2MB
        
        # Scan with 1MB limit
        scanner = FileScanner(project_dir, max_file_size_mb=1.0)
        result = scanner.scan()
        
        file_paths = [f.path for f in result.files]
        assert "large.txt" not in file_paths
    
    def test_get_ignore_matcher(self, project_dir):
        """Test getting the ignore matcher."""
        scanner = FileScanner(project_dir, respect_ignore=True)
        matcher = scanner.get_ignore_matcher()
        
        assert matcher is not None
        assert len(matcher.patterns) > 0


class TestFileScannerEdgeCases:
    """Edge case tests for FileScanner."""
    
    def test_empty_directory(self):
        """Test scanning an empty directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            scanner = FileScanner(tmpdir)
            result = scanner.scan()
            
            assert result.total_files == 0
    
    def test_directory_with_only_hidden_files(self):
        """Test scanning directory with only hidden files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, ".hidden"), "w") as f:
                f.write("hidden content")
            
            scanner = FileScanner(tmpdir, skip_hidden=True)
            result = scanner.scan()
            
            # Hidden files should be skipped
            assert len(result.files) == 0
    
    def test_include_hidden_files(self):
        """Test including hidden files in scan."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, ".hidden"), "w") as f:
                f.write("hidden content")
            with open(os.path.join(tmpdir, "visible.txt"), "w") as f:
                f.write("visible content")
            
            scanner = FileScanner(tmpdir, skip_hidden=False)
            result = scanner.scan()
            
            file_paths = [f.path for f in result.files]
            assert ".hidden" in file_paths
            assert "visible.txt" in file_paths
