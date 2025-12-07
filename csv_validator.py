"""
CSV validation logic for Anki Vocabulary Import Tool.

Handles parsing and validation of semicolon-delimited vocabulary CSV data
extracted from images by Claude.
"""

import re
from typing import List, Tuple, Optional
from dataclasses import dataclass, field
from enum import Enum


class ValidationSeverity(Enum):
    """Severity level for validation issues."""
    ERROR = "error"
    WARNING = "warning"


@dataclass
class ValidationIssue:
    """Represents a validation issue found in the CSV."""
    line_number: int
    severity: ValidationSeverity
    message: str
    original_line: str
    suggested_fix: Optional[str] = None


@dataclass
class VocabularyEntry:
    """Represents a single vocabulary entry."""
    front: str
    back: str
    line_number: int


@dataclass
class ValidationResult:
    """Result of CSV validation."""
    entries: List[VocabularyEntry] = field(default_factory=list)
    issues: List[ValidationIssue] = field(default_factory=list)
    
    @property
    def is_valid(self) -> bool:
        """Check if there are no errors (warnings are OK)."""
        return not any(
            issue.severity == ValidationSeverity.ERROR 
            for issue in self.issues
        )
    
    @property
    def has_warnings(self) -> bool:
        """Check if there are any warnings."""
        return any(
            issue.severity == ValidationSeverity.WARNING 
            for issue in self.issues
        )
    
    @property
    def errors(self) -> List[ValidationIssue]:
        """Get only error-level issues."""
        return [i for i in self.issues if i.severity == ValidationSeverity.ERROR]
    
    @property
    def warnings(self) -> List[ValidationIssue]:
        """Get only warning-level issues."""
        return [i for i in self.issues if i.severity == ValidationSeverity.WARNING]


def unescape_semicolons(text: str) -> str:
    """
    Unescape doubled semicolons in text.
    
    Args:
        text: Text with potentially escaped semicolons (;;)
    
    Returns:
        Text with ;; replaced by ;
    """
    return text.replace(";;", ";")


def count_unescaped_semicolons(line: str) -> int:
    """
    Count semicolons that are not escaped (not part of ;;).
    
    Args:
        line: The line to check
    
    Returns:
        Count of unescaped semicolons
    """
    count = 0
    i = 0
    while i < len(line):
        if line[i] == ';':
            if i + 1 < len(line) and line[i + 1] == ';':
                # Escaped semicolon (;;), skip both characters
                i += 2
            else:
                # Unescaped semicolon
                count += 1
                i += 1
        else:
            i += 1
    return count


def split_on_delimiter(line: str) -> Tuple[str, str]:
    """
    Split a line on the first unescaped semicolon.
    
    Args:
        line: The line to split
    
    Returns:
        Tuple of (front, back) parts
    
    Raises:
        ValueError: If no valid delimiter found
    """
    i = 0
    while i < len(line):
        if line[i] == ';':
            if i + 1 < len(line) and line[i + 1] == ';':
                # Escaped semicolon (;;), skip both characters
                i += 2
            else:
                # Found the delimiter - split here
                front = line[:i]
                back = line[i + 1:]
                # Unescape and strip both parts
                return front.replace(";;", ";").strip(), back.replace(";;", ";").strip()
        else:
            i += 1
    
    raise ValueError("No delimiter found")


def is_suspicious_entry(text: str, is_front: bool = True) -> Tuple[bool, Optional[str]]:
    """
    Check if a vocabulary entry looks suspicious.
    
    Args:
        text: The text to check
        is_front: Whether this is the front (source language) of the card
    
    Returns:
        Tuple of (is_suspicious, reason)
    """
    # Too short
    if len(text) <= 2:
        return True, f"very short ({len(text)} chars)"
    
    # Only numbers
    if text.replace(" ", "").replace(",", "").replace(".", "").isdigit():
        return True, "contains only numbers"
    
    # Only punctuation
    if all(c in ".,;:!?-_()[]{}\"'" or c.isspace() for c in text):
        return True, "contains only punctuation"
    
    # Check for German verbs that might be missing conjugations (front only)
    if is_front:
        text_lower = text.lower()
        # If it ends with common German verb infinitive endings
        german_verb_endings = ("en", "ern", "eln")
        if text_lower.endswith(german_verb_endings):
            # Check if it looks like a single verb without conjugation
            # Verbs with conjugation typically have commas: "denken, denkt, hat gedacht"
            if "," not in text and " " not in text:
                return True, "German verb might be missing conjugations (Präsens/Perfekt)"
    
    return False, None


def validate_csv(csv_content: str, skip_empty_lines: bool = True) -> ValidationResult:
    """
    Validate CSV content extracted from an image.
    
    Args:
        csv_content: Raw CSV string with semicolon delimiters
        skip_empty_lines: Whether to silently skip empty lines
    
    Returns:
        ValidationResult with entries and any issues
    """
    result = ValidationResult()
    
    lines = csv_content.strip().split("\n")
    
    for line_num, line in enumerate(lines, start=1):
        # Handle empty lines
        stripped = line.strip()
        if not stripped:
            if not skip_empty_lines:
                result.issues.append(ValidationIssue(
                    line_number=line_num,
                    severity=ValidationSeverity.WARNING,
                    message="Empty line",
                    original_line=line,
                ))
            continue
        
        # Check delimiter count
        delimiter_count = count_unescaped_semicolons(stripped)
        
        if delimiter_count == 0:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.ERROR,
                message="No delimiter (;) found",
                original_line=stripped,
            ))
            continue
        
        if delimiter_count > 1:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.ERROR,
                message=f"Multiple delimiters found ({delimiter_count}). Use ;; to escape semicolons in text.",
                original_line=stripped,
            ))
            continue
        
        # Parse the entry
        try:
            front, back = split_on_delimiter(stripped)
        except ValueError as e:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.ERROR,
                message=str(e),
                original_line=stripped,
            ))
            continue
        
        # Check for empty columns
        if not front:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.ERROR,
                message="Front (source language) column is empty",
                original_line=stripped,
            ))
            continue
        
        if not back:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.ERROR,
                message="Back (translation) column is empty",
                original_line=stripped,
            ))
            continue
        
        # Check for suspicious entries (warnings only)
        suspicious_front, reason_front = is_suspicious_entry(front, is_front=True)
        if suspicious_front:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.WARNING,
                message=f"Front entry looks suspicious: {reason_front}",
                original_line=stripped,
            ))
        
        suspicious_back, reason_back = is_suspicious_entry(back, is_front=False)
        if suspicious_back:
            result.issues.append(ValidationIssue(
                line_number=line_num,
                severity=ValidationSeverity.WARNING,
                message=f"Back entry looks suspicious: {reason_back}",
                original_line=stripped,
            ))
        
        # Add valid entry
        result.entries.append(VocabularyEntry(
            front=front,
            back=back,
            line_number=line_num,
        ))
    
    return result


def format_validation_report(result: ValidationResult) -> str:
    """
    Format a validation result as a human-readable report.
    
    Args:
        result: ValidationResult to format
    
    Returns:
        Formatted string report
    """
    lines = []
    
    if result.is_valid:
        lines.append(f"✅ Validation passed: {len(result.entries)} entries")
    else:
        lines.append(f"❌ Validation failed: {len(result.errors)} errors")
    
    if result.has_warnings:
        lines.append(f"⚠️  {len(result.warnings)} warnings")
    
    if result.issues:
        lines.append("\nIssues:")
        for issue in result.issues:
            icon = "❌" if issue.severity == ValidationSeverity.ERROR else "⚠️"
            lines.append(f"  {icon} Line {issue.line_number}: {issue.message}")
            lines.append(f"     Original: {issue.original_line}")
            if issue.suggested_fix:
                lines.append(f"     Suggested: {issue.suggested_fix}")
    
    return "\n".join(lines)


def entries_to_tuples(entries: List[VocabularyEntry]) -> List[Tuple[str, str]]:
    """
    Convert vocabulary entries to list of (front, back) tuples.
    
    Args:
        entries: List of VocabularyEntry objects
    
    Returns:
        List of (front, back) tuples for use with AnkiClient
    """
    return [(e.front, e.back) for e in entries]


def parse_csv_lenient(csv_content: str) -> List[Tuple[str, str]]:
    """
    Parse CSV content leniently, skipping invalid lines.
    
    Use this when you want to extract as much as possible
    without strict validation.
    
    Args:
        csv_content: Raw CSV string
    
    Returns:
        List of (front, back) tuples
    """
    result = []
    
    for line in csv_content.strip().split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        
        if count_unescaped_semicolons(stripped) != 1:
            continue
        
        try:
            front, back = split_on_delimiter(stripped)
            if front and back:
                result.append((front, back))
        except ValueError:
            continue
    
    return result

