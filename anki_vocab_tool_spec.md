# Specification: German Vocabulary Anki Import Tool

## Overview

Build a command-line tool that automates adding German-French vocabulary flashcards to an existing Anki deck. The tool takes an image of a vocabulary sheet (typically from "Die Deutschprofis" textbook), extracts the vocabulary using Claude API, validates the output, and imports it into Anki via the AnkiConnect REST API.

## Requirements

### Prerequisites

- Python 3.10+
- Anki desktop application running with AnkiConnect add-on installed (add-on code: 2055492159)
- Anthropic API key (for Claude vision)

### Input

- An image file (JPEG, PNG) containing a vocabulary list
- The vocabulary sheets are from German language learning materials
- Format: German word/phrase on the left, translation on the right (may be in English on the sheet, but we want French translations)

### Output

- Flashcards added to an existing Anki deck
- Each vocabulary entry creates cards that work BOTH ways:
  - German → French (front: German, back: French)
  - French → German (front: French, back: German)

## Architecture

### Step 1: Image Processing with Claude API

Send the image to Claude API (claude-sonnet-4-20250514 or later) with vision capabilities.

**Step 1a: Language Detection (if --front-lang is "auto")**

```
Analyze this image of a vocabulary sheet. What is the PRIMARY language of the vocabulary being taught (the words/phrases to learn, not the translations)?

Respond with ONLY the language name in lowercase, e.g.: "german", "spanish", "english"
```

**Step 1b: Vocabulary Extraction**

The prompt is dynamically built based on the language options:

```
You are a vocabulary extraction assistant. Analyze this image of a {front_lang} vocabulary sheet and extract all vocabulary entries.

Output a CSV with exactly two columns:
- Column 1: {front_lang_display} word or phrase (include article for nouns if applicable, e.g., "der Turm, die Türme" for German)
- Column 2: {back_lang_display} translation

Rules:
1. For nouns, include the article and plural form as shown (e.g., "der Wunsch, die Wünsche" for German, "el libro, los libros" for Spanish)
2. For verbs, include the conjugation pattern if shown (e.g., "schenken, schenkt, hat geschenkt")
3. Translate to {back_lang_upper}, not any other language (even if the source shows translations in a different language)
4. One vocabulary entry per line
5. Use semicolon (;) as delimiter (to avoid conflicts with commas in text)
6. Do not include headers
7. Do not include empty lines
8. Escape any semicolons within the text by doubling them (;;)
9. This will be used for flashcards - the user needs to learn vocabulary BOTH ways ({front_lang} → {back_lang} and {back_lang} → {front_lang}), so ensure translations are accurate and complete.

Output ONLY the CSV content, no explanations or markdown formatting.

Example output format for German → French:
der Turm, die Türme;la tour, les tours
Skateboard fahren, fährt, ist gefahren;faire du skateboard
denken, denkt, hat gedacht;penser
noch nicht;pas encore
```

### Step 2: CSV Validation

Before importing, validate the CSV:

1. **Format validation:**
   - Each line must contain exactly one semicolon (delimiter)
   - No empty lines
   - Both columns must have content

2. **Content validation:**
   - German column should not be empty
   - French column should not be empty
   - Warn if a line looks suspicious (e.g., contains only numbers, too short)

3. **Error handling:**
   - If validation fails, display the problematic lines
   - Ask user to confirm before proceeding, or allow manual correction
   - Option to skip invalid lines

### Step 3: AnkiConnect Integration

Use the AnkiConnect REST API (http://localhost:8765) to add cards.

**Required AnkiConnect actions:**

1. `deckNames` - Verify the target deck exists
2. `modelNames` - Verify the note type exists
3. `addNotes` - Batch add the vocabulary cards

**Note type options:**

Option A: Use built-in "Basic (and reversed card)" note type
- This automatically creates both directions (German→French and French→German)
- Front field: German
- Back field: French

Option B: Use existing custom note type if user has one configured

**AnkiConnect request format:**

```json
{
  "action": "addNotes",
  "version": 6,
  "params": {
    "notes": [
      {
        "deckName": "German::Vocabulary",
        "modelName": "Basic (and reversed card)",
        "fields": {
          "Front": "der Turm, die Türme",
          "Back": "la tour, les tours"
        },
        "options": {
          "allowDuplicate": false,
          "duplicateScope": "deck"
        },
        "tags": ["deutschprofis", "lektion3"]
      }
    ]
  }
}
```

## CLI Interface

```bash
# Basic usage (auto-detect source language, translate to French)
python anki_vocab.py image.jpg --deck "German::Vocabulary"

# Explicit languages
python anki_vocab.py image.jpg --deck "German::Vocabulary" --front-lang german --back-lang french

# Auto-detect source language, translate to English
python anki_vocab.py image.jpg --deck "Spanish::Vocabulary" --front-lang auto --back-lang english

# With all options
python anki_vocab.py image.jpg \
  --deck "German::Vocabulary" \
  --front-lang german \
  --back-lang french \
  --tags "deutschprofis,lektion3" \
  --model "Basic (and reversed card)" \
  --dry-run \
  --output vocab.csv

# List available decks
python anki_vocab.py --list-decks

# Validate connection
python anki_vocab.py --check-connection
```

### CLI Arguments

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `image` | Yes | - | Path to vocabulary image |
| `--deck` | Yes | - | Target Anki deck name |
| `--front-lang` | No | "auto" | Language for card front (e.g., "german", "english", "auto") |
| `--back-lang` | No | "french" | Language for card back / translations |
| `--tags` | No | [] | Comma-separated tags to add |
| `--model` | No | "Basic (and reversed card)" | Anki note type |
| `--dry-run` | No | False | Extract and validate only, don't import |
| `--output` | No | None | Save extracted CSV to file |
| `--skip-validation` | No | False | Skip interactive validation |
| `--list-decks` | No | - | List all Anki decks and exit |
| `--check-connection` | No | - | Test AnkiConnect connection and exit |

### Language Options

**Supported language values:**
- `german`, `french`, `english`, `spanish`, `italian`, `portuguese`, `dutch`, `russian`, `chinese`, `japanese`, `arabic`, etc.
- `auto` - Auto-detect from image content (uses Claude to identify the source language)

**Auto-detection behavior:**
- When `--front-lang auto` is used, Claude first analyzes the image to detect the source language
- The detected language is displayed for user confirmation before proceeding
- Useful when processing vocabulary sheets from unknown sources

## Error Handling

### AnkiConnect Errors

- Connection refused → "Anki is not running or AnkiConnect is not installed"
- Deck not found → List available decks and prompt user
- Duplicate cards → Report count of skipped duplicates

### Claude API Errors

- API key invalid → Clear error message with setup instructions
- Image too large → Suggest resizing
- Rate limit → Retry with exponential backoff

### CSV Parsing Errors

- Display problematic lines with line numbers
- Allow user to edit inline or skip

## Configuration

Support a config file (`~/.anki_vocab.json` or `.anki_vocab.json` in current directory):

```json
{
  "anthropic_api_key": "sk-ant-...",
  "default_deck": "German::Vocabulary",
  "default_front_lang": "auto",
  "default_back_lang": "french",
  "default_tags": ["deutschprofis"],
  "default_model": "Basic (and reversed card)",
  "anki_connect_url": "http://localhost:8765"
}
```

Environment variable `ANTHROPIC_API_KEY` should also be supported.

## Output Example

```
$ python anki_vocab.py lektion3.jpg --deck "German::Vocabulary" --tags "lektion3"

🌍 Detecting source language...
✅ Detected: German

🔍 Analyzing image with Claude (German → French)...
✅ Extracted 25 vocabulary entries

📋 Preview:
  1. der Turm, die Türme → la tour, les tours
  2. Skateboard fahren, fährt, ist gefahren → faire du skateboard
  3. denken, denkt, hat gedacht → penser
  ... (22 more)

⚠️  Validation:
  - Line 15: French translation seems short: "y" - Keep? [y/n/edit]

Proceed with import? [Y/n] y

📤 Importing to Anki...
✅ Added 24 new cards (both directions: German ↔ French)
⏭️  Skipped 1 duplicate

Done! Cards added to "German::Vocabulary"
```

**Example with explicit languages:**

```
$ python anki_vocab.py spanish_vocab.jpg --deck "Spanish" --front-lang spanish --back-lang english

🔍 Analyzing image with Claude (Spanish → English)...
✅ Extracted 18 vocabulary entries

📋 Preview:
  1. el libro, los libros → the book, the books
  2. hablar, habla, ha hablado → to speak
  ...
```

## File Structure

```
anki-vocab-tool/
├── anki_vocab.py          # Main CLI entry point
├── claude_extractor.py    # Claude API image processing
├── csv_validator.py       # CSV validation logic
├── anki_client.py         # AnkiConnect API wrapper
├── config.py              # Configuration handling
├── requirements.txt       # Dependencies
└── README.md              # Usage documentation
```

## Dependencies

```
anthropic>=0.18.0
requests>=2.28.0
```

## Testing Checklist

- [ ] AnkiConnect connection test
- [ ] Claude API extraction with sample image
- [ ] Language auto-detection works correctly
- [ ] Explicit language options work (--front-lang, --back-lang)
- [ ] CSV validation with valid data
- [ ] CSV validation with malformed data
- [ ] Duplicate detection works
- [ ] Tags are applied correctly
- [ ] Both card directions are created
- [ ] Dry-run mode doesn't modify Anki
- [ ] Config file is loaded correctly
- [ ] Environment variables work
- [ ] Different language pairs work (German-French, Spanish-English, etc.)

## Future Enhancements (Out of Scope)

- GUI interface
- Batch processing multiple images
- Support for other language pairs
- Integration with other flashcard apps
- Audio pronunciation fetching
