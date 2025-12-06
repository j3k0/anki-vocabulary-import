"""
Tests for CSV validation logic.

These tests do not require Anki to be running.
"""

import pytest
from csv_validator import (
    validate_csv,
    ValidationSeverity,
    count_unescaped_semicolons,
    split_on_delimiter,
    is_suspicious_entry,
    entries_to_tuples,
    parse_csv_lenient,
    unescape_semicolons,
)


class TestSemicolonHandling:
    """Tests for semicolon parsing and escaping."""
    
    def test_count_unescaped_single(self):
        assert count_unescaped_semicolons("hello;world") == 1
    
    def test_count_unescaped_none(self):
        assert count_unescaped_semicolons("hello world") == 0
    
    def test_count_unescaped_multiple(self):
        # "a;b;c" has 2 semicolons
        assert count_unescaped_semicolons("a;b;c") == 2
        assert count_unescaped_semicolons("a;b;c;d") == 3
    
    def test_count_unescaped_with_escaped(self):
        # ;; is escaped, so only count the single ;
        assert count_unescaped_semicolons("hello;;world;test") == 1
    
    def test_count_only_escaped(self):
        # ;; should count as 0 unescaped
        assert count_unescaped_semicolons("hello;;world") == 0
    
    def test_split_simple(self):
        front, back = split_on_delimiter("hello;world")
        assert front == "hello"
        assert back == "world"
    
    def test_split_with_spaces(self):
        front, back = split_on_delimiter("  hello  ;  world  ")
        assert front == "hello"
        assert back == "world"
    
    def test_split_with_escaped_semicolon(self):
        front, back = split_on_delimiter("hello;;there;world")
        assert front == "hello;there"
        assert back == "world"
    
    def test_split_no_delimiter_raises(self):
        with pytest.raises(ValueError):
            split_on_delimiter("no delimiter here")
    
    def test_unescape(self):
        assert unescape_semicolons("hello;;world") == "hello;world"
        assert unescape_semicolons("a;;b;;c") == "a;b;c"
        assert unescape_semicolons("normal") == "normal"


class TestSuspiciousEntryDetection:
    """Tests for detecting suspicious entries."""
    
    def test_very_short_suspicious(self):
        is_sus, reason = is_suspicious_entry("a")
        assert is_sus is True
        assert "short" in reason
    
    def test_very_short_two_chars_suspicious(self):
        is_sus, reason = is_suspicious_entry("ab")
        assert is_sus is True
    
    def test_normal_length_ok(self):
        is_sus, _ = is_suspicious_entry("hello")
        assert is_sus is False
    
    def test_only_numbers_suspicious(self):
        is_sus, reason = is_suspicious_entry("12345")
        assert is_sus is True
        assert "numbers" in reason
    
    def test_numbers_with_text_ok(self):
        is_sus, _ = is_suspicious_entry("12 apples")
        assert is_sus is False
    
    def test_only_punctuation_suspicious(self):
        is_sus, reason = is_suspicious_entry("...,,,")
        assert is_sus is True
        assert "punctuation" in reason


class TestValidateCSV:
    """Tests for the main validate_csv function."""
    
    def test_valid_csv(self, sample_valid_csv):
        result = validate_csv(sample_valid_csv)
        assert result.is_valid
        assert len(result.entries) == 5
        assert result.entries[0].front == "der Turm, die Türme"
        assert result.entries[0].back == "la tour, les tours"
    
    def test_malformed_csv(self, sample_malformed_csv):
        result = validate_csv(sample_malformed_csv)
        assert not result.is_valid
        assert len(result.errors) > 0
        # Should have at least: no delimiter, empty front, empty back, multiple delimiters
        error_messages = [e.message for e in result.errors]
        assert any("No delimiter" in m for m in error_messages)
    
    def test_csv_with_warnings(self, sample_csv_with_warnings):
        result = validate_csv(sample_csv_with_warnings)
        # Should be valid but have warnings
        assert result.is_valid
        assert result.has_warnings
        # "y" and "123;456" should trigger warnings
        assert len(result.warnings) >= 2
    
    def test_csv_with_escaped_semicolons(self, sample_csv_with_escaped_semicolons):
        result = validate_csv(sample_csv_with_escaped_semicolons)
        assert result.is_valid
        # First entry should have unescaped semicolons
        assert result.entries[0].front == "Beispiel; Test"
        assert result.entries[0].back == "exemple; test"
    
    def test_empty_lines_skipped(self):
        csv = "hello;world\n\ngoodbye;monde"
        result = validate_csv(csv, skip_empty_lines=True)
        assert result.is_valid
        assert len(result.entries) == 2
    
    def test_empty_lines_reported(self):
        csv = "hello;world\n\ngoodbye;monde"
        result = validate_csv(csv, skip_empty_lines=False)
        assert result.has_warnings
        assert any("Empty line" in w.message for w in result.warnings)
    
    def test_whitespace_trimmed(self):
        csv = "  hello  ;  world  \n  foo  ;  bar  "
        result = validate_csv(csv)
        assert result.is_valid
        assert result.entries[0].front == "hello"
        assert result.entries[0].back == "world"
    
    def test_empty_front_column(self):
        csv = ";just back"
        result = validate_csv(csv)
        assert not result.is_valid
        assert any("Front" in e.message and "empty" in e.message for e in result.errors)
    
    def test_empty_back_column(self):
        csv = "just front;"
        result = validate_csv(csv)
        assert not result.is_valid
        assert any("Back" in e.message and "empty" in e.message for e in result.errors)
    
    def test_multiple_unescaped_semicolons(self):
        csv = "a;b;c"
        result = validate_csv(csv)
        assert not result.is_valid
        assert any("Multiple delimiters" in e.message for e in result.errors)


class TestHelperFunctions:
    """Tests for helper functions."""
    
    def test_entries_to_tuples(self):
        from csv_validator import VocabularyEntry
        
        entries = [
            VocabularyEntry(front="hello", back="bonjour", line_number=1),
            VocabularyEntry(front="goodbye", back="au revoir", line_number=2),
        ]
        
        tuples = entries_to_tuples(entries)
        assert tuples == [("hello", "bonjour"), ("goodbye", "au revoir")]
    
    def test_parse_csv_lenient(self):
        # Mix of valid and invalid lines
        csv = """valid;entry
no delimiter here
another;valid
;empty front
too;many;semicolons"""
        
        result = parse_csv_lenient(csv)
        # Should only get the 2 valid entries
        assert len(result) == 2
        assert result[0] == ("valid", "entry")
        assert result[1] == ("another", "valid")


class TestEdgeCases:
    """Tests for edge cases."""
    
    def test_unicode_content(self):
        csv = "der Bär;l'ours\ndie Größe;la taille"
        result = validate_csv(csv)
        assert result.is_valid
        assert result.entries[0].front == "der Bär"
        assert result.entries[1].back == "la taille"
    
    def test_german_special_chars(self):
        csv = "der Wunsch, die Wünsche;le souhait, les souhaits\ngroß;grand"
        result = validate_csv(csv)
        assert result.is_valid
        assert "ü" in result.entries[0].front
        assert "ß" in result.entries[1].front
    
    def test_long_entry(self):
        front = "Skateboard fahren, fährt, ist gefahren"
        back = "faire du skateboard"
        csv = f"{front};{back}"
        result = validate_csv(csv)
        assert result.is_valid
        assert result.entries[0].front == front
    
    def test_single_entry(self):
        csv = "hello;world"
        result = validate_csv(csv)
        assert result.is_valid
        assert len(result.entries) == 1
    
    def test_empty_input(self):
        result = validate_csv("")
        assert result.is_valid
        assert len(result.entries) == 0
    
    def test_only_whitespace(self):
        result = validate_csv("   \n   \n   ")
        assert result.is_valid
        assert len(result.entries) == 0

