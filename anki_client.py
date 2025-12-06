"""
AnkiConnect API wrapper for Anki Vocabulary Import Tool.

Provides a Python interface to the AnkiConnect REST API.
Default endpoint: http://localhost:8765
"""

import json
import requests
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


class AnkiConnectError(Exception):
    """Base exception for AnkiConnect errors."""
    pass


class AnkiConnectionError(AnkiConnectError):
    """Raised when unable to connect to Anki."""
    pass


class AnkiDeckNotFoundError(AnkiConnectError):
    """Raised when the specified deck doesn't exist."""
    pass


class AnkiModelNotFoundError(AnkiConnectError):
    """Raised when the specified note model doesn't exist."""
    pass


@dataclass
class AddNotesResult:
    """Result of adding notes to Anki."""
    added: int
    duplicates: int
    failed: int
    note_ids: List[int]
    errors: List[str]


class AnkiClient:
    """
    Client for interacting with Anki via AnkiConnect.
    
    Requires Anki to be running with AnkiConnect add-on installed.
    Add-on code: 2055492159
    """
    
    ANKI_CONNECT_VERSION = 6
    
    def __init__(self, url: str = "http://localhost:8765"):
        """
        Initialize the AnkiConnect client.
        
        Args:
            url: AnkiConnect API endpoint URL
        """
        self.url = url
    
    def _invoke(self, action: str, **params) -> Any:
        """
        Invoke an AnkiConnect action.
        
        Args:
            action: The AnkiConnect action name
            **params: Parameters for the action
        
        Returns:
            The result from AnkiConnect
        
        Raises:
            AnkiConnectionError: If unable to connect to Anki
            AnkiConnectError: If AnkiConnect returns an error
        """
        request_data = {
            "action": action,
            "version": self.ANKI_CONNECT_VERSION,
        }
        
        if params:
            request_data["params"] = params
        
        try:
            response = requests.post(
                self.url,
                json=request_data,
                timeout=30
            )
            response.raise_for_status()
        except requests.exceptions.ConnectionError:
            raise AnkiConnectionError(
                "Cannot connect to Anki. Please ensure:\n"
                "1. Anki is running\n"
                "2. AnkiConnect add-on is installed (code: 2055492159)\n"
                "3. AnkiConnect is listening on " + self.url
            )
        except requests.exceptions.Timeout:
            raise AnkiConnectionError(
                f"Connection to Anki timed out. Is Anki responding at {self.url}?"
            )
        except requests.exceptions.RequestException as e:
            raise AnkiConnectionError(f"Request to Anki failed: {e}")
        
        result = response.json()
        
        error = result.get("error")
        if error:
            error_msg = str(error)
            
            # Check for specific error types
            if "deck was not found" in error_msg.lower():
                raise AnkiDeckNotFoundError(error_msg)
            if "model was not found" in error_msg.lower():
                raise AnkiModelNotFoundError(error_msg)
            
            # Check if this is a per-note error (e.g., duplicates)
            # AnkiConnect returns these as a string representation of a list
            if error_msg.startswith("[") and "duplicate" in error_msg.lower():
                # Per-note duplicate errors - return None result, caller will handle
                return result.get("result")
            
            raise AnkiConnectError(error_msg)
        
        return result.get("result")
    
    def check_connection(self) -> bool:
        """
        Test the connection to Anki.
        
        Returns:
            True if connection is successful
        
        Raises:
            AnkiConnectionError: If unable to connect
        """
        try:
            version = self._invoke("version")
            return version is not None
        except AnkiConnectError:
            raise
    
    def get_version(self) -> int:
        """
        Get the AnkiConnect version.
        
        Returns:
            AnkiConnect version number
        """
        return self._invoke("version")
    
    def deck_names(self) -> List[str]:
        """
        Get all deck names.
        
        Returns:
            List of deck names
        """
        return self._invoke("deckNames")
    
    def deck_exists(self, deck_name: str) -> bool:
        """
        Check if a deck exists.
        
        Args:
            deck_name: Name of the deck to check
        
        Returns:
            True if deck exists
        """
        decks = self.deck_names()
        return deck_name in decks
    
    def model_names(self) -> List[str]:
        """
        Get all note type (model) names.
        
        Returns:
            List of model names
        """
        return self._invoke("modelNames")
    
    def model_exists(self, model_name: str) -> bool:
        """
        Check if a note type (model) exists.
        
        Args:
            model_name: Name of the model to check
        
        Returns:
            True if model exists
        """
        models = self.model_names()
        return model_name in models
    
    def create_deck(self, deck_name: str) -> int:
        """
        Create a new deck.
        
        Args:
            deck_name: Name of the deck to create
        
        Returns:
            Deck ID
        """
        return self._invoke("createDeck", deck=deck_name)
    
    def delete_decks(self, deck_names: List[str], cards_too: bool = True) -> None:
        """
        Delete decks.
        
        Args:
            deck_names: Names of decks to delete
            cards_too: Whether to delete cards in the decks
        """
        self._invoke("deleteDecks", decks=deck_names, cardsToo=cards_too)
    
    def add_note(
        self,
        deck_name: str,
        model_name: str,
        front: str,
        back: str,
        tags: Optional[List[str]] = None,
        allow_duplicate: bool = False,
        duplicate_scope: str = "deck"
    ) -> Optional[int]:
        """
        Add a single note to Anki.
        
        Args:
            deck_name: Target deck name
            model_name: Note type name
            front: Front field content
            back: Back field content
            tags: Optional list of tags
            allow_duplicate: Whether to allow duplicate notes
            duplicate_scope: Scope for duplicate checking ("deck" or "collection")
        
        Returns:
            Note ID if successful, None if duplicate
        """
        note = {
            "deckName": deck_name,
            "modelName": model_name,
            "fields": {
                "Front": front,
                "Back": back,
            },
            "options": {
                "allowDuplicate": allow_duplicate,
                "duplicateScope": duplicate_scope,
            },
            "tags": tags or [],
        }
        
        return self._invoke("addNote", note=note)
    
    def add_notes(
        self,
        deck_name: str,
        model_name: str,
        entries: List[tuple],
        tags: Optional[List[str]] = None,
        allow_duplicate: bool = False,
        duplicate_scope: str = "deck"
    ) -> AddNotesResult:
        """
        Add multiple notes to Anki in batch.
        
        Args:
            deck_name: Target deck name
            model_name: Note type name
            entries: List of (front, back) tuples
            tags: Optional list of tags to apply to all notes
            allow_duplicate: Whether to allow duplicate notes
            duplicate_scope: Scope for duplicate checking
        
        Returns:
            AddNotesResult with counts and any errors
        """
        # Verify deck exists
        if not self.deck_exists(deck_name):
            available = self.deck_names()
            raise AnkiDeckNotFoundError(
                f"Deck '{deck_name}' not found. Available decks: {available}"
            )
        
        # Verify model exists
        if not self.model_exists(model_name):
            available = self.model_names()
            raise AnkiModelNotFoundError(
                f"Model '{model_name}' not found. Available models: {available}"
            )
        
        # Process results
        added = 0
        duplicates = 0
        failed = 0
        note_ids = []
        errors = []
        
        # Add notes one by one to properly handle duplicates
        # (AnkiConnect's batch addNotes fails entirely if any note is a duplicate)
        for front, back in entries:
            note = {
                "deckName": deck_name,
                "modelName": model_name,
                "fields": {
                    "Front": front,
                    "Back": back,
                },
                "options": {
                    "allowDuplicate": allow_duplicate,
                    "duplicateScope": duplicate_scope,
                },
                "tags": tags or [],
            }
            
            try:
                note_id = self._invoke("addNote", note=note)
                if note_id is not None:
                    added += 1
                    note_ids.append(note_id)
                else:
                    duplicates += 1
            except AnkiConnectError as e:
                error_msg = str(e).lower()
                if "duplicate" in error_msg:
                    duplicates += 1
                else:
                    failed += 1
                    errors.append(str(e))
        
        return AddNotesResult(
            added=added,
            duplicates=duplicates,
            failed=failed,
            note_ids=note_ids,
            errors=errors,
        )
    
    def find_notes(self, query: str) -> List[int]:
        """
        Find notes matching a query.
        
        Args:
            query: Anki search query
        
        Returns:
            List of note IDs
        """
        return self._invoke("findNotes", query=query)
    
    def delete_notes(self, note_ids: List[int]) -> None:
        """
        Delete notes by ID.
        
        Args:
            note_ids: List of note IDs to delete
        """
        self._invoke("deleteNotes", notes=note_ids)
    
    def get_deck_stats(self, deck_name: str) -> Dict[str, Any]:
        """
        Get statistics for a deck.
        
        Args:
            deck_name: Name of the deck
        
        Returns:
            Dictionary with deck statistics
        """
        # Get deck ID first
        deck_names_to_ids = self._invoke("deckNamesAndIds")
        if deck_name not in deck_names_to_ids:
            raise AnkiDeckNotFoundError(f"Deck '{deck_name}' not found")
        
        deck_id = deck_names_to_ids[deck_name]
        stats = self._invoke("getDeckStats", decks=[deck_id])
        
        return stats.get(str(deck_id), {})

