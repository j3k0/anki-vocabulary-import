"""
Tests for AnkiConnect client.

These tests require Anki to be running with AnkiConnect add-on installed.
Tests use temporary decks named "ankivocab-test-*" to avoid affecting user data.
"""

import pytest
import time
import functools
from anki_client import (
    AnkiClient,
    AnkiConnectionError,
    AnkiDeckNotFoundError,
    AnkiModelNotFoundError,
    AddNotesResult,
)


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
    return pytest.mark.anki(wrapper)


class TestConnection:
    """Tests for AnkiConnect connection."""
    
    @requires_anki
    def test_check_connection(self, anki_client):
        assert anki_client.check_connection() is True
    
    @requires_anki
    def test_get_version(self, anki_client):
        version = anki_client.get_version()
        assert isinstance(version, int)
        assert version >= 6
    
    def test_connection_error_bad_url(self):
        client = AnkiClient(url="http://localhost:99999")
        with pytest.raises(AnkiConnectionError):
            client.check_connection()


class TestDeckOperations:
    """Tests for deck-related operations."""
    
    @requires_anki
    def test_deck_names(self, anki_client):
        decks = anki_client.deck_names()
        assert isinstance(decks, list)
        # There should be at least one deck
        assert len(decks) >= 1
    
    @requires_anki
    def test_create_and_delete_deck(self, anki_client, test_deck_name):
        # Create deck
        deck_id = anki_client.create_deck(test_deck_name)
        assert deck_id is not None
        
        # Verify it exists
        assert anki_client.deck_exists(test_deck_name)
        
        # Delete deck
        anki_client.delete_decks([test_deck_name])
        
        # Verify it's gone
        assert not anki_client.deck_exists(test_deck_name)
    
    @requires_anki
    def test_deck_exists_false(self, anki_client):
        assert anki_client.deck_exists("nonexistent-deck-12345") is False


class TestModelOperations:
    """Tests for note type (model) operations."""
    
    @requires_anki
    def test_model_names(self, anki_client):
        models = anki_client.model_names()
        assert isinstance(models, list)
        # Basic model should exist
        assert "Basic" in models
    
    @requires_anki
    def test_model_exists(self, anki_client):
        assert anki_client.model_exists("Basic") is True
        assert anki_client.model_exists("Basic (and reversed card)") is True
    
    @requires_anki
    def test_model_not_exists(self, anki_client):
        assert anki_client.model_exists("nonexistent-model-12345") is False


class TestNoteOperations:
    """Tests for note adding operations."""
    
    @requires_anki
    def test_add_single_note(self, anki_client, anki_test_deck):
        note_id = anki_client.add_note(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            front="test front",
            back="test back",
            tags=["test-tag"],
        )
        
        assert note_id is not None
        assert isinstance(note_id, int)
    
    @requires_anki
    def test_add_notes_batch(self, anki_client, anki_test_deck, vocabulary_entries):
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=vocabulary_entries,
            tags=["test-batch"],
        )
        
        assert isinstance(result, AddNotesResult)
        assert result.added == len(vocabulary_entries)
        assert result.duplicates == 0
        assert len(result.note_ids) == len(vocabulary_entries)
    
    @requires_anki
    def test_add_notes_duplicates_rejected(self, anki_client, anki_test_deck):
        entries = [("duplicate front", "duplicate back")]
        
        # Add first time
        result1 = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries,
        )
        assert result1.added == 1
        
        # Add again - should be rejected as duplicate
        result2 = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=entries,
        )
        assert result2.added == 0
        assert result2.duplicates == 1
    
    @requires_anki
    def test_add_notes_invalid_deck(self, anki_client):
        with pytest.raises(AnkiDeckNotFoundError):
            anki_client.add_notes(
                deck_name="nonexistent-deck-12345",
                model_name="Basic",
                entries=[("front", "back")],
            )
    
    @requires_anki
    def test_add_notes_invalid_model(self, anki_client, anki_test_deck):
        with pytest.raises(AnkiModelNotFoundError):
            anki_client.add_notes(
                deck_name=anki_test_deck,
                model_name="nonexistent-model-12345",
                entries=[("front", "back")],
            )
    
    @requires_anki
    def test_add_notes_with_tags(self, anki_client, anki_test_deck):
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=[("tagged front", "tagged back")],
            tags=["tag1", "tag2"],
        )
        
        assert result.added == 1


class TestFindAndDeleteNotes:
    """Tests for finding and deleting notes."""
    
    @requires_anki
    def test_find_notes(self, anki_client, anki_test_deck):
        # Add a note first
        unique_text = f"unique-{int(time.time() * 1000)}"
        anki_client.add_note(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            front=unique_text,
            back="test back",
        )
        
        # Find it
        note_ids = anki_client.find_notes(f'deck:"{anki_test_deck}" front:"{unique_text}"')
        assert len(note_ids) == 1
    
    @requires_anki
    def test_delete_notes(self, anki_client, anki_test_deck):
        # Add a note
        note_id = anki_client.add_note(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            front="to delete",
            back="will be removed",
        )
        
        # Delete it
        anki_client.delete_notes([note_id])
        
        # Verify it's gone
        note_ids = anki_client.find_notes(f'deck:"{anki_test_deck}" front:"to delete"')
        assert len(note_ids) == 0


class TestUnicodeSupport:
    """Tests for Unicode content handling."""
    
    @requires_anki
    def test_german_umlauts(self, anki_client, anki_test_deck):
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=[
                ("der Bär", "l'ours"),
                ("die Größe", "la taille"),
                ("schön", "beau"),
            ],
        )
        
        assert result.added == 3
    
    @requires_anki
    def test_french_accents(self, anki_client, anki_test_deck):
        result = anki_client.add_notes(
            deck_name=anki_test_deck,
            model_name="Basic (and reversed card)",
            entries=[
                ("hello", "éléphant"),
                ("cafe", "café"),
                ("heart", "cœur"),
            ],
        )
        
        assert result.added == 3

