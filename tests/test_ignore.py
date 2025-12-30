"""Tests for the ignore pattern module."""

import tempfile
import os
import pytest

from token_profiler.ignore import IgnorePatternMatcher, IgnorePattern


class TestIgnorePattern:
    """Tests for IgnorePattern dataclass."""
    
    def test_normal_pattern(self):
        """Test normal pattern is not negation."""
        pattern = IgnorePattern(
            pattern="*.log",
            source_file=".gitignore",
            line_number=1,
        )
        assert not pattern.is_negation
    
    def test_negation_pattern(self):
        """Test negation pattern detection."""
        pattern = IgnorePattern(
            pattern="!important.log",
            source_file=".gitignore",
            line_number=1,
        )
        assert pattern.is_negation


class TestIgnorePatternMatcher:
    """Tests for IgnorePatternMatcher class."""
    
    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory with test files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create .gitignore
            gitignore_path = os.path.join(tmpdir, ".gitignore")
            with open(gitignore_path, "w") as f:
                f.write("# Comment line\n")
                f.write("*.log\n")
                f.write("build/\n")
                f.write("node_modules/\n")
            
            # Create .rooignore
            rooignore_path = os.path.join(tmpdir, ".rooignore")
            with open(rooignore_path, "w") as f:
                f.write("*.lock\n")
                f.write("dist/\n")
            
            # Create some test files
            os.makedirs(os.path.join(tmpdir, "src"))
            os.makedirs(os.path.join(tmpdir, "build"))
            
            with open(os.path.join(tmpdir, "app.log"), "w") as f:
                f.write("log content")
            with open(os.path.join(tmpdir, "src", "main.py"), "w") as f:
                f.write("print('hello')")
            with open(os.path.join(tmpdir, "package-lock.json"), "w") as f:
                f.write("{}")
            with open(os.path.join(tmpdir, "yarn.lock"), "w") as f:
                f.write("# yarn lock file")
            
            yield tmpdir
    
    def test_load_gitignore_patterns(self, temp_dir):
        """Test loading patterns from .gitignore."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        patterns = [p.pattern for p in matcher.patterns]
        assert "*.log" in patterns
        assert "build/" in patterns
    
    def test_load_rooignore_patterns(self, temp_dir):
        """Test loading patterns from .rooignore."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        patterns = [p.pattern for p in matcher.patterns]
        assert "*.lock" in patterns
        assert "dist/" in patterns
    
    def test_skip_comments(self, temp_dir):
        """Test that comment lines are skipped."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        patterns = [p.pattern for p in matcher.patterns]
        assert "# Comment line" not in patterns
    
    def test_is_ignored_log_file(self, temp_dir):
        """Test that .log files are ignored."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        assert matcher.is_ignored("app.log")
        assert matcher.is_ignored("debug.log")
    
    def test_is_not_ignored_py_file(self, temp_dir):
        """Test that .py files are not ignored."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        assert not matcher.is_ignored("src/main.py")
    
    def test_is_ignored_lock_file(self, temp_dir):
        """Test that .lock files are ignored (from .rooignore)."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        # Note: *.lock pattern matches files ending in .lock, not package-lock.json
        # This is expected gitignore behavior - the pattern matches the extension
        assert matcher.is_ignored("yarn.lock")  # This matches *.lock
        assert not matcher.is_ignored("package-lock.json")  # This has .json extension
    
    def test_get_matching_pattern(self, temp_dir):
        """Test getting the matching pattern for a file."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        pattern = matcher.get_matching_pattern("app.log")
        assert pattern is not None
        assert pattern.pattern == "*.log"
    
    def test_get_summary(self, temp_dir):
        """Test getting pattern summary."""
        matcher = IgnorePatternMatcher(temp_dir)
        
        summary = matcher.get_summary()
        assert summary["total_patterns"] > 0
        assert ".gitignore" in summary["sources"]
        assert ".rooignore" in summary["sources"]
    
    def test_empty_directory(self):
        """Test matcher with no ignore files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            matcher = IgnorePatternMatcher(tmpdir)
            
            assert len(matcher.patterns) == 0
            assert not matcher.is_ignored("any_file.txt")


class TestIgnorePatternValidation:
    """Tests for ignore pattern validation."""
    
    @pytest.fixture
    def temp_dir_with_files(self):
        """Create a directory with files for validation testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create .gitignore with various patterns
            gitignore_path = os.path.join(tmpdir, ".gitignore")
            with open(gitignore_path, "w") as f:
                f.write("*.log\n")  # Should match
                f.write("*.xyz\n")  # Should not match anything
                f.write("src/\n")   # Should match directory
            
            # Create files
            os.makedirs(os.path.join(tmpdir, "src"))
            
            with open(os.path.join(tmpdir, "app.log"), "w") as f:
                f.write("log")
            with open(os.path.join(tmpdir, "debug.log"), "w") as f:
                f.write("log")
            with open(os.path.join(tmpdir, "src", "main.py"), "w") as f:
                f.write("code")
            with open(os.path.join(tmpdir, "README.md"), "w") as f:
                f.write("readme")
            
            yield tmpdir
    
    def test_validate_effective_pattern(self, temp_dir_with_files):
        """Test validation identifies effective patterns."""
        matcher = IgnorePatternMatcher(temp_dir_with_files)
        
        all_files = ["app.log", "debug.log", "src/main.py", "README.md"]
        results = matcher.validate_patterns(all_files)
        
        # Find the *.log pattern result
        log_result = next(r for r in results if r.pattern.pattern == "*.log")
        
        assert log_result.is_effective
        assert len(log_result.matched_files) == 2
    
    def test_validate_unused_pattern(self, temp_dir_with_files):
        """Test validation identifies unused patterns."""
        matcher = IgnorePatternMatcher(temp_dir_with_files)
        
        all_files = ["app.log", "debug.log", "src/main.py", "README.md"]
        results = matcher.validate_patterns(all_files)
        
        # Find the *.xyz pattern result
        xyz_result = next(r for r in results if r.pattern.pattern == "*.xyz")
        
        assert not xyz_result.is_effective
        assert len(xyz_result.matched_files) == 0
        assert xyz_result.has_issues
