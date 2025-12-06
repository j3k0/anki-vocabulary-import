"""
Tests for Claude API integration with real API calls.

These tests require a valid Anthropic API key to be available via:
- anthropic-api-key file in project root
- ANTHROPIC_API_KEY environment variable
- Config file

Tests are skipped if no API key is available.
"""

import pytest
import functools
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import load_config
from claude_extractor import ClaudeExtractor, ClaudeExtractorError
from csv_validator import validate_csv


# Test data directory
TEST_DATA_DIR = Path(__file__).parent / "data"
TEST_IMAGE = TEST_DATA_DIR / "image1.jpg"


def requires_api_key(func):
    """Decorator to skip tests if no API key is available or has issues."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        config = load_config()
        api_key = config.get_api_key()
        if not api_key:
            pytest.skip("No Anthropic API key available")
        try:
            return func(*args, **kwargs)
        except ClaudeExtractorError as e:
            error_msg = str(e).lower()
            if "credit balance" in error_msg or "billing" in error_msg:
                pytest.skip("API key has insufficient credits")
            raise
    return pytest.mark.claude_api(wrapper)


def requires_test_image(func):
    """Decorator to skip tests if test image is not available."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not TEST_IMAGE.exists():
            pytest.skip(f"Test image not found: {TEST_IMAGE}")
        return func(*args, **kwargs)
    return wrapper


@pytest.fixture
def api_key():
    """Get API key from config."""
    config = load_config()
    key = config.get_api_key()
    if not key:
        pytest.skip("No Anthropic API key available")
    return key


@pytest.fixture
def extractor(api_key):
    """Create a ClaudeExtractor instance."""
    return ClaudeExtractor(api_key=api_key)


class TestLanguageDetection:
    """Tests for language detection with real Claude API."""
    
    @requires_api_key
    @requires_test_image
    def test_detect_german_language(self, extractor):
        """Test that Claude correctly detects German as the source language."""
        detected = extractor.detect_language(str(TEST_IMAGE))
        
        assert detected.lower() == "german", f"Expected 'german', got '{detected}'"
    
    @requires_api_key
    @requires_test_image
    def test_detect_language_returns_lowercase(self, extractor):
        """Test that language detection returns lowercase."""
        detected = extractor.detect_language(str(TEST_IMAGE))
        
        assert detected == detected.lower()


class TestVocabularyExtraction:
    """Tests for vocabulary extraction with real Claude API."""
    
    @requires_api_key
    @requires_test_image
    def test_extract_german_to_french(self, extractor):
        """Test extraction of German vocabulary with French translations."""
        csv_content = extractor.extract_vocabulary(
            image_path=str(TEST_IMAGE),
            front_lang="german",
            back_lang="french",
        )
        
        # Validate the CSV
        result = validate_csv(csv_content)
        
        # Should have extracted vocabulary entries
        assert len(result.entries) > 0, "No vocabulary entries extracted"
        
        # Should be valid (no errors)
        assert result.is_valid, f"Validation errors: {[e.message for e in result.errors]}"
        
        # Check that some expected German words were extracted
        fronts = [e.front.lower() for e in result.entries]
        
        # The image contains these German words
        expected_words = ["turm", "skateboard", "denken", "wunsch"]
        found_count = sum(1 for w in expected_words if any(w in f for f in fronts))
        
        assert found_count >= 2, f"Expected to find at least 2 of {expected_words}, found {found_count}"
    
    @requires_api_key
    @requires_test_image
    def test_extract_german_to_english(self, extractor):
        """Test extraction with English translations (matching image source)."""
        csv_content = extractor.extract_vocabulary(
            image_path=str(TEST_IMAGE),
            front_lang="german",
            back_lang="english",
        )
        
        result = validate_csv(csv_content)
        
        assert len(result.entries) > 0
        assert result.is_valid
        
        # Check that translations look like English
        backs = [e.back.lower() for e in result.entries]
        
        # The image has English translations like "think", "wish", "skateboard"
        english_indicators = ["think", "wish", "skateboard", "already", "show"]
        found_english = sum(1 for w in english_indicators if any(w in b for b in backs))
        
        assert found_english >= 2, "Translations don't appear to be in English"
    
    @requires_api_key
    @requires_test_image
    def test_extraction_count(self, extractor):
        """Test that we extract a reasonable number of entries."""
        csv_content = extractor.extract_vocabulary(
            image_path=str(TEST_IMAGE),
            front_lang="german",
            back_lang="french",
        )
        
        result = validate_csv(csv_content)
        
        # The test image has approximately 30+ vocabulary entries
        assert len(result.entries) >= 20, f"Expected at least 20 entries, got {len(result.entries)}"
    
    @requires_api_key
    @requires_test_image
    def test_verb_conjugation_preserved(self, extractor):
        """Test that verb conjugations are preserved in extraction."""
        csv_content = extractor.extract_vocabulary(
            image_path=str(TEST_IMAGE),
            front_lang="german",
            back_lang="french",
        )
        
        result = validate_csv(csv_content)
        
        # Look for verb entries that should have conjugation patterns
        # e.g., "denken, denkt, hat gedacht"
        verb_patterns = ["denkt", "gedacht", "gefahren", "gemacht", "geschenkt"]
        
        all_fronts = " ".join(e.front.lower() for e in result.entries)
        found_conjugations = sum(1 for v in verb_patterns if v in all_fronts)
        
        assert found_conjugations >= 2, "Verb conjugations not properly preserved"
    
    @requires_api_key
    @requires_test_image
    def test_noun_articles_preserved(self, extractor):
        """Test that German noun articles are preserved."""
        csv_content = extractor.extract_vocabulary(
            image_path=str(TEST_IMAGE),
            front_lang="german",
            back_lang="french",
        )
        
        result = validate_csv(csv_content)
        
        # Look for entries with German articles
        fronts = [e.front for e in result.entries]
        
        articles_found = sum(1 for f in fronts if f.startswith(("der ", "die ", "das ")))
        
        assert articles_found >= 3, f"Expected at least 3 nouns with articles, found {articles_found}"


class TestEndToEndWithClaude:
    """End-to-end tests using real Claude API."""
    
    @requires_api_key
    @requires_test_image
    def test_full_extraction_pipeline(self, extractor):
        """Test the complete extraction pipeline."""
        # Step 1: Detect language
        detected_lang = extractor.detect_language(str(TEST_IMAGE))
        assert detected_lang.lower() == "german"
        
        # Step 2: Extract vocabulary
        csv_content = extractor.extract_vocabulary(
            image_path=str(TEST_IMAGE),
            front_lang=detected_lang,
            back_lang="french",
        )
        
        # Step 3: Validate
        result = validate_csv(csv_content)
        assert result.is_valid
        assert len(result.entries) >= 20
        
        # Step 4: Convert to tuples (ready for Anki)
        from csv_validator import entries_to_tuples
        tuples = entries_to_tuples(result.entries)
        
        assert len(tuples) >= 20
        assert all(isinstance(t, tuple) and len(t) == 2 for t in tuples)


class TestErrorHandling:
    """Tests for error handling with Claude API."""
    
    def test_invalid_api_key(self):
        """Test that invalid API key raises appropriate error."""
        from claude_extractor import APIKeyError
        
        with pytest.raises(APIKeyError):
            ClaudeExtractor(api_key="")
    
    @requires_api_key
    def test_nonexistent_image(self, extractor):
        """Test error handling for non-existent image."""
        from claude_extractor import ImageError
        
        with pytest.raises(ImageError) as exc_info:
            extractor.extract_vocabulary(
                image_path="/nonexistent/path/image.jpg",
                front_lang="german",
                back_lang="french",
            )
        
        assert "not found" in str(exc_info.value).lower()

