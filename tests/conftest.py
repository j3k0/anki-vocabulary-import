"""
Pytest fixtures for Anki Vocabulary Import Tool tests.

Test deck naming convention: ankivocab-test-<timestamp>
This ensures test operations never affect user's real Anki decks.
"""

import time
import pytest
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def test_deck_name():
    """Generate a unique test deck name with timestamp."""
    timestamp = int(time.time() * 1000)
    return f"ankivocab-test-{timestamp}"


@pytest.fixture
def sample_valid_csv():
    """Sample valid CSV data for testing."""
    return """der Turm, die Türme;la tour, les tours
Skateboard fahren, fährt, ist gefahren;faire du skateboard
denken, denkt, hat gedacht;penser
noch nicht;pas encore
der Wunsch, die Wünsche;le souhait, les souhaits"""


@pytest.fixture
def sample_malformed_csv():
    """Sample malformed CSV data for testing validation."""
    return """der Turm, die Türme;la tour, les tours
this line has no delimiter
;only back content
only front content;
der Wunsch, die Wünsche;le souhait;extra semicolon"""


@pytest.fixture
def sample_csv_with_warnings():
    """Sample CSV with suspicious but valid entries."""
    return """der Turm, die Türme;la tour, les tours
ja;y
123;456
der Wunsch, die Wünsche;le souhait, les souhaits"""


@pytest.fixture
def sample_csv_with_escaped_semicolons():
    """Sample CSV with escaped semicolons (;;)."""
    return """Beispiel;; Test;exemple;; test
normal entry;entrée normale"""


@pytest.fixture
def mock_claude_response():
    """Mock Claude API response for vocabulary extraction."""
    return """der Turm, die Türme;la tour, les tours
Skateboard fahren, fährt, ist gefahren;faire du skateboard
denken, denkt, hat gedacht;penser"""


@pytest.fixture
def mock_language_detection_response():
    """Mock Claude API response for language detection."""
    return "german"


@pytest.fixture
def anki_client():
    """
    Create an AnkiClient instance for testing.
    
    Note: Tests using this fixture require Anki to be running
    with AnkiConnect add-on installed.
    """
    from anki_client import AnkiClient
    return AnkiClient()


@pytest.fixture
def anki_test_deck(anki_client, test_deck_name):
    """
    Create a test deck and clean it up after the test.
    
    Yields the deck name for use in tests.
    """
    # Create the test deck
    try:
        anki_client.create_deck(test_deck_name)
    except Exception as e:
        pytest.skip(f"Could not create test deck (is Anki running?): {e}")
    
    yield test_deck_name
    
    # Cleanup: delete the test deck
    try:
        anki_client.delete_decks([test_deck_name])
    except Exception:
        pass  # Best effort cleanup


@pytest.fixture
def vocabulary_entries():
    """Sample vocabulary entries as list of tuples."""
    return [
        ("der Turm, die Türme", "la tour, les tours"),
        ("denken, denkt, hat gedacht", "penser"),
        ("noch nicht", "pas encore"),
    ]



