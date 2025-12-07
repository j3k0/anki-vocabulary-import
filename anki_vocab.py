#!/usr/bin/env python3
"""
Anki Vocabulary Import Tool

A CLI tool that extracts vocabulary from images using Claude's vision API
and imports flashcards to Anki via AnkiConnect.
"""

import argparse
import sys
from pathlib import Path
from typing import Optional, List

from config import load_config, Config
from claude_extractor import (
    ClaudeExtractor,
    ClaudeExtractorError,
    APIKeyError,
    get_language_display,
)
from csv_validator import (
    validate_csv,
    format_validation_report,
    entries_to_tuples,
    ValidationSeverity,
)
from anki_client import (
    AnkiClient,
    AnkiConnectError,
    AnkiConnectionError,
    AnkiDeckNotFoundError,
)


def print_status(icon: str, message: str) -> None:
    """Print a status message with icon."""
    print(f"{icon} {message}")


def print_error(message: str) -> None:
    """Print an error message."""
    print(f"❌ {message}", file=sys.stderr)


def check_connection(config: Config) -> bool:
    """
    Check AnkiConnect connection.
    
    Returns:
        True if connection successful, False otherwise
    """
    client = AnkiClient(url=config.anki_connect_url)
    
    try:
        client.check_connection()
        version = client.get_version()
        print_status("✅", f"Connected to Anki (AnkiConnect v{version})")
        return True
    except AnkiConnectionError as e:
        print_error(str(e))
        return False


def list_decks(config: Config) -> bool:
    """
    List all available Anki decks.
    
    Returns:
        True if successful, False otherwise
    """
    client = AnkiClient(url=config.anki_connect_url)
    
    try:
        decks = client.deck_names()
        print_status("📚", f"Available decks ({len(decks)}):")
        for deck in sorted(decks):
            print(f"    • {deck}")
        return True
    except AnkiConnectionError as e:
        print_error(str(e))
        return False


def preview_entries(entries: list, max_preview: int = 5) -> None:
    """Print a preview of vocabulary entries."""
    print_status("📋", "Preview:")
    
    for i, entry in enumerate(entries[:max_preview], start=1):
        print(f"  {i}. {entry.front} → {entry.back}")
    
    remaining = len(entries) - max_preview
    if remaining > 0:
        print(f"  ... ({remaining} more)")


def prompt_confirm(message: str, default: bool = True) -> bool:
    """
    Prompt user for confirmation.
    
    Args:
        message: The prompt message
        default: Default value if user presses Enter
    
    Returns:
        User's choice
    """
    suffix = "[Y/n]" if default else "[y/N]"
    
    try:
        response = input(f"\n{message} {suffix} ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    
    if not response:
        return default
    
    return response in ("y", "yes")


def prompt_handle_warning(issue, entry_text: str) -> str:
    """
    Prompt user to handle a warning.
    
    Returns:
        'keep', 'skip', or 'edit'
    """
    print(f"\n⚠️  Line {issue.line_number}: {issue.message}")
    print(f"   Content: {entry_text}")
    
    try:
        response = input("   Keep? [y/n/e(dit)] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return "keep"
    
    if response in ("n", "no"):
        return "skip"
    elif response in ("e", "edit"):
        return "edit"
    else:
        return "keep"


def run_extraction(
    image_path: str,
    deck: str,
    front_lang: str,
    back_lang: str,
    tags: List[str],
    model: str,
    dry_run: bool,
    output_file: Optional[str],
    skip_validation: bool,
    config: Config,
) -> bool:
    """
    Run the main extraction and import workflow.
    
    Returns:
        True if successful, False otherwise
    """
    # Verify image exists
    if not Path(image_path).exists():
        print_error(f"Image file not found: {image_path}")
        return False
    
    # Get API key
    api_key = config.get_api_key()
    if not api_key:
        print_error(
            "Anthropic API key not found.\n"
            "Set it via:\n"
            "  1. Environment variable: ANTHROPIC_API_KEY\n"
            "  2. Config file: ~/.anki_vocab.json"
        )
        return False
    
    # Initialize clients
    try:
        extractor = ClaudeExtractor(api_key=api_key)
    except APIKeyError as e:
        print_error(str(e))
        return False
    
    anki = AnkiClient(url=config.anki_connect_url)
    
    # Check Anki connection (unless dry-run)
    if not dry_run:
        try:
            anki.check_connection()
        except AnkiConnectionError as e:
            print_error(str(e))
            return False
        
        # Verify deck exists
        if not anki.deck_exists(deck):
            print_error(f"Deck not found: {deck}")
            print("\nAvailable decks:")
            for d in sorted(anki.deck_names()):
                print(f"    • {d}")
            return False
    
    # Step 1: Language detection (if auto)
    actual_front_lang = front_lang
    if front_lang == "auto":
        print_status("🌍", "Detecting source language...")
        try:
            detected = extractor.detect_language(image_path)
            actual_front_lang = detected
            print_status("✅", f"Detected: {get_language_display(detected)}")
        except ClaudeExtractorError as e:
            print_error(f"Language detection failed: {e}")
            return False
    
    # Step 2: Extract vocabulary
    front_display = get_language_display(actual_front_lang)
    back_display = get_language_display(back_lang)
    
    print_status("🔍", f"Analyzing image with Claude ({front_display} → {back_display})...")
    
    try:
        csv_content = extractor.extract_vocabulary(
            image_path=image_path,
            front_lang=actual_front_lang,
            back_lang=back_lang,
        )
    except ClaudeExtractorError as e:
        print_error(f"Extraction failed: {e}")
        return False
    
    # Save CSV if requested
    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(csv_content)
        print_status("💾", f"Saved CSV to: {output_file}")
    
    # Step 3: Validate CSV
    validation = validate_csv(csv_content)
    
    if not validation.is_valid:
        print_error("Validation failed:")
        print(format_validation_report(validation))
        return False
    
    print_status("✅", f"Extracted {len(validation.entries)} vocabulary entries")
    
    # Preview entries
    preview_entries(validation.entries)
    
    # Handle warnings interactively
    entries_to_import = list(validation.entries)
    
    if validation.has_warnings and not skip_validation:
        print_status("⚠️", "Validation warnings:")
        
        for issue in validation.warnings:
            # Find the corresponding entry
            entry = next(
                (e for e in entries_to_import if e.line_number == issue.line_number),
                None
            )
            
            if entry:
                action = prompt_handle_warning(issue, f"{entry.front} → {entry.back}")
                
                if action == "skip":
                    entries_to_import.remove(entry)
                    print(f"   Skipped")
                elif action == "edit":
                    # Simple edit - just let them re-type
                    try:
                        new_front = input(f"   New front [{entry.front}]: ").strip()
                        new_back = input(f"   New back [{entry.back}]: ").strip()
                        if new_front:
                            entry.front = new_front
                        if new_back:
                            entry.back = new_back
                    except (EOFError, KeyboardInterrupt):
                        print()
    
    if not entries_to_import:
        print_error("No entries to import")
        return False
    
    # Dry-run stops here
    if dry_run:
        print_status("🔍", f"Dry-run complete. {len(entries_to_import)} entries would be imported.")
        return True
    
    # Confirm import
    if not prompt_confirm(f"Proceed with import to '{deck}'?"):
        print("Import cancelled.")
        return False
    
    # Step 4: Import to Anki
    print_status("📤", "Importing to Anki...")
    
    try:
        result = anki.add_notes(
            deck_name=deck,
            model_name=model,
            entries=entries_to_tuples(entries_to_import),
            tags=tags,
        )
    except AnkiConnectError as e:
        print_error(f"Import failed: {e}")
        return False
    
    # Report results
    print_status(
        "✅",
        f"Added {result.added} new cards (both directions: {front_display} ↔ {back_display})"
    )
    
    if result.duplicates > 0:
        print_status("⏭️", f"Skipped {result.duplicates} duplicates")
    
    print(f"\nDone! Cards added to \"{deck}\"")
    
    return True


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Extract vocabulary from images and import to Anki",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s image.jpg --deck "German::Vocabulary"
  %(prog)s image.jpg --deck "German::Vocabulary" --front-lang german --back-lang french
  %(prog)s image.jpg --deck "Spanish" --front-lang auto --back-lang english
  %(prog)s image.jpg --deck "German" --tags "lektion3,chapter1" --dry-run
  %(prog)s --list-decks
  %(prog)s --check-connection
        """,
    )
    
    # Positional argument
    parser.add_argument(
        "image",
        nargs="?",
        help="Path to vocabulary image",
    )
    
    # Required arguments (when processing image)
    parser.add_argument(
        "--deck",
        help="Target Anki deck name",
    )
    
    # Language options
    parser.add_argument(
        "--front-lang",
        default=None,
        help='Language for card front (default: "auto" for detection)',
    )
    parser.add_argument(
        "--back-lang",
        default=None,
        help='Language for translations (default: "french")',
    )
    
    # Card options
    parser.add_argument(
        "--tags",
        default="",
        help="Comma-separated tags to add to cards",
    )
    parser.add_argument(
        "--model",
        default=None,
        help='Anki note type (default: "Basic (and reversed card)")',
    )
    
    # Operation modes
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and validate only, don't import",
    )
    parser.add_argument(
        "--output",
        help="Save extracted CSV to file",
    )
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Skip interactive validation prompts",
    )
    
    # Utility commands
    parser.add_argument(
        "--list-decks",
        action="store_true",
        help="List all Anki decks and exit",
    )
    parser.add_argument(
        "--check-connection",
        action="store_true",
        help="Test AnkiConnect connection and exit",
    )
    
    # Config
    parser.add_argument(
        "--config",
        help="Path to config file",
    )
    
    args = parser.parse_args()
    
    # Load configuration
    try:
        config = load_config(args.config)
    except FileNotFoundError as e:
        print_error(str(e))
        return 1
    except Exception as e:
        print_error(f"Failed to load config: {e}")
        return 1
    
    # Apply defaults from config
    front_lang = args.front_lang or config.default_front_lang
    back_lang = args.back_lang or config.default_back_lang
    model = args.model or config.default_model
    
    # Parse tags
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    if not tags and config.default_tags:
        tags = config.default_tags
    
    # Handle utility commands
    if args.check_connection:
        return 0 if check_connection(config) else 1
    
    if args.list_decks:
        return 0 if list_decks(config) else 1
    
    # Validate required arguments for extraction
    if not args.image:
        parser.error("image is required (or use --list-decks / --check-connection)")
    
    if not args.deck and not config.default_deck:
        parser.error("--deck is required")
    
    deck = args.deck or config.default_deck
    
    # Run extraction
    success = run_extraction(
        image_path=args.image,
        deck=deck,
        front_lang=front_lang,
        back_lang=back_lang,
        tags=tags,
        model=model,
        dry_run=args.dry_run,
        output_file=args.output,
        skip_validation=args.skip_validation,
        config=config,
    )
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())



