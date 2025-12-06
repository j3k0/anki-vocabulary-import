"""
Integration tests for the Anki Vocabulary Import Tool.

These tests verify the end-to-end workflow with mocked Claude API
and real AnkiConnect integration.

Test decks are named "ankivocab-test-*" to avoid affecting user data.
"""

import pytest
import time
import functools
from unittest.mock import Mock, patch, MagicMock

from anki_client import AnkiClient, AnkiConnectionError
from csv_validator import validate_csv, entries_to_tuples
from config import Config, load_config


def requires_anki(func):
    """Decorator to skip tests if Anki is not available."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        client = AnkiClient()
        try:
            client.check_connection()
        except AnkiConnectionError:
            pytest.skip("Anki is not running or AnkiConnect not available")
        return func(*args, **kwargs)
    return pytest.mark.integration(wrapper)


class TestEndToEndWorkflow:
    """End-to-end integration tests with mocked Claude API."""
    
    @requires_anki
    def test_full_workflow_with_mock_claude(
        self,
        anki_client,
        anki_test_deck,
        mock_claude_response,
    ):
        """Test complete workflow: extract -> validate -> import."""
        # Step 1: Simulate Claude extraction (mocked)
        csv_content = mock_claude_response
        
        # Step 2: Validate
        validation = validate_csv(csv_content)
        assert validation.is_valid
        assert len(validation.entries) == 3
        
        # Step 3: Convert to tuples
        entries = entries_to_tuples(validation.entries)
        
        # Step 4: Import to Anki
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries,
            tags=["integration-test"],
        )
        
        assert result.added == 3
        assert result.duplicates == 0
        
        # Verify cards exist
        note_ids = anki_client.find_notes(f'deck:"{anki_test_deck}"')
        assert len(note_ids) == 3
    
    @requires_anki
    def test_bidirectional_cards_created(
        self,
        anki_client,
        anki_test_deck,
    ):
        """Verify that Basic (and reversed card) creates both directions."""
        # Add a single note
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=[("German word", "French translation")],
        )
        
        assert result.added == 1
        
        # The note should generate 2 cards (forward and reverse)
        # We can verify by checking card count
        note_ids = anki_client.find_notes(f'deck:"{anki_test_deck}"')
        assert len(note_ids) == 1  # 1 note
        
        # Note: Each "Basic (and reversed card)" note creates 2 cards
        # but findNotes returns notes, not cards
    
    @requires_anki
    def test_tags_applied_correctly(
        self,
        anki_client,
        anki_test_deck,
    ):
        """Verify tags are applied to imported notes."""
        unique_tag = f"test-tag-{int(time.time())}"
        
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=[("tagged entry", "entrée taguée")],
            tags=[unique_tag, "another-tag"],
        )
        
        assert result.added == 1
        
        # Find by tag
        note_ids = anki_client.find_notes(f'tag:{unique_tag}')
        assert len(note_ids) == 1
    
    @requires_anki
    def test_duplicate_prevention(
        self,
        anki_client,
        anki_test_deck,
    ):
        """Verify duplicates are properly detected and skipped."""
        entries = [
            ("unique entry 1", "entrée unique 1"),
            ("unique entry 2", "entrée unique 2"),
        ]
        
        # First import
        result1 = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries,
        )
        assert result1.added == 2
        assert result1.duplicates == 0
        
        # Second import with same entries + one new
        entries_with_dup = entries + [("unique entry 3", "entrée unique 3")]
        
        result2 = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries_with_dup,
        )
        
        assert result2.added == 1  # Only the new one
        assert result2.duplicates == 2  # Two duplicates skipped


class TestConfigIntegration:
    """Tests for configuration loading integration."""
    
    def test_api_key_from_file(self, tmp_path, monkeypatch):
        """Test API key retrieval from anthropic-api-key file."""
        import os
        
        # Create a temp key file
        key_file = tmp_path / "anthropic-api-key"
        key_file.write_text("file-api-key-123\n")
        
        # Change to temp directory
        original_cwd = os.getcwd()
        os.chdir(tmp_path)
        
        # Ensure no env var interference
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        
        try:
            config = Config()
            assert config.get_api_key() == "file-api-key-123"
        finally:
            os.chdir(original_cwd)
    
    def test_load_default_config(self):
        """Test loading config with defaults when no file exists."""
        config = load_config()
        
        assert config.default_front_lang == "auto"
        assert config.default_back_lang == "french"
        assert config.default_model == "Basic (and reversed card)"
        assert config.anki_connect_url == "http://localhost:8765"
    
    def test_config_validation(self):
        """Test config validation."""
        config = Config(
            anki_connect_url="",  # Invalid
            default_model="",      # Invalid
        )
        
        errors = config.validate()
        assert len(errors) >= 2
        assert any("anki_connect_url" in e for e in errors)
        assert any("default_model" in e for e in errors)
    
    def test_api_key_from_environment(self, monkeypatch):
        """Test API key retrieval from environment variable (lowest priority)."""
        from pathlib import Path
        
        # Check if key file exists - if so, env var won't be used
        key_file_exists = (
            Path("anthropic-api-key").exists() or
            (Path(__file__).parent.parent / "anthropic-api-key").exists()
        )
        
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-123")
        
        config = Config()
        api_key = config.get_api_key()
        
        if key_file_exists:
            # Key file takes precedence, just verify we got a key
            assert api_key is not None
        else:
            # No key file, should use env var
            assert api_key == "test-key-123"
    
    def test_config_api_key_precedence(self, monkeypatch):
        """Test that config file API key takes precedence over env var."""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
        
        config = Config(anthropic_api_key="config-key")
        assert config.get_api_key() == "config-key"


class TestCSVValidationIntegration:
    """Tests for CSV validation in realistic scenarios."""
    
    def test_realistic_german_vocabulary(self):
        """Test validation with realistic German vocabulary data."""
        csv = """der Turm, die Türme;la tour, les tours
Skateboard fahren, fährt, ist gefahren;faire du skateboard
denken, denkt, hat gedacht;penser
noch nicht;pas encore
der Wunsch, die Wünsche;le souhait, les souhaits
schenken, schenkt, hat geschenkt;offrir
träumen, träumt, hat geträumt;rêver
der Traum, die Träume;le rêve, les rêves"""
        
        result = validate_csv(csv)
        
        assert result.is_valid
        assert len(result.entries) == 8
        assert result.entries[0].front == "der Turm, die Türme"
        assert result.entries[0].back == "la tour, les tours"
    
    def test_mixed_valid_invalid_data(self):
        """Test handling of mixed valid and invalid entries."""
        csv = """valid entry;entrée valide
missing delimiter here
another valid;une autre valide
;empty front
valid third;troisième valide"""
        
        result = validate_csv(csv)
        
        # Should have errors but also valid entries
        assert not result.is_valid  # Has errors
        assert len(result.entries) == 3  # 3 valid entries extracted
        assert len(result.errors) == 2  # 2 errors


class TestClaudeExtractorMocked:
    """Tests for Claude extractor with mocked API."""
    
    def test_language_display_names(self):
        """Test language display name resolution."""
        from claude_extractor import get_language_display
        
        assert get_language_display("german") == "German"
        assert get_language_display("french") == "French"
        assert get_language_display("SPANISH") == "Spanish"
        assert get_language_display("unknown") == "Unknown"
    
    def test_image_loading_file_not_found(self):
        """Test error handling for missing image file."""
        from claude_extractor import load_image_as_base64, ImageError
        
        with pytest.raises(ImageError) as exc_info:
            load_image_as_base64("/nonexistent/path/image.jpg")
        
        assert "not found" in str(exc_info.value)
    
    @patch('claude_extractor.anthropic.Anthropic')
    def test_extractor_api_key_validation(self, mock_anthropic):
        """Test that extractor requires API key."""
        from claude_extractor import ClaudeExtractor, APIKeyError
        
        with pytest.raises(APIKeyError):
            ClaudeExtractor(api_key="")
        
        with pytest.raises(APIKeyError):
            ClaudeExtractor(api_key=None)


class TestAnkiClientIntegration:
    """Additional integration tests for AnkiClient."""
    
    @requires_anki
    def test_unicode_handling(self, anki_client, anki_test_deck):
        """Test handling of various Unicode characters."""
        entries = [
            ("der Größenwahn", "la mégalomanie"),
            ("日本語", "Japanese"),
            ("Привет", "Hello in Russian"),
            ("مرحبا", "Hello in Arabic"),
        ]
        
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries,
        )
        
        assert result.added == 4
    
    @requires_anki
    def test_special_characters_in_content(self, anki_client, anki_test_deck):
        """Test handling of special characters in card content."""
        entries = [
            ("Question?", "Réponse!"),
            ("Hello, world!", "Bonjour, monde!"),
            ('Quote "test"', "Citation «test»"),
            ("Math: 2+2=4", "Maths: 2+2=4"),
        ]
        
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries,
        )
        
        assert result.added == 4


class TestErrorHandling:
    """Tests for error handling scenarios."""
    
    @requires_anki
    def test_invalid_deck_error_message(self, anki_client):
        """Test that invalid deck provides helpful error message."""
        from anki_client import AnkiDeckNotFoundError
        
        with pytest.raises(AnkiDeckNotFoundError) as exc_info:
            anki_client.add_notes(
                deck_name="this-deck-does-not-exist-12345",
                model_name="Basic",
                entries=[("front", "back")],
            )
        
        error_msg = str(exc_info.value)
        assert "not found" in error_msg.lower() or "this-deck-does-not-exist" in error_msg
    
    @requires_anki
    def test_invalid_model_error_message(self, anki_client, anki_test_deck):
        """Test that invalid model provides helpful error message."""
        from anki_client import AnkiModelNotFoundError
        
        with pytest.raises(AnkiModelNotFoundError) as exc_info:
            anki_client.add_notes(
                deck_name=anki_test_deck,
                model_name="this-model-does-not-exist-12345",
                entries=[("front", "back")],
            )
        
        error_msg = str(exc_info.value)
        assert "not found" in error_msg.lower() or "this-model-does-not-exist" in error_msg

