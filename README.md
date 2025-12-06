# Anki Vocabulary Import Tool

A command-line tool that extracts vocabulary from images using Claude's vision API and imports flashcards to Anki via AnkiConnect.

Perfect for digitizing vocabulary sheets from language learning textbooks like "Die Deutschprofis" and creating bidirectional flashcards automatically.

## Features

- **Image-to-Flashcard**: Extract vocabulary from photos of vocabulary sheets
- **AI-Powered**: Uses Claude's vision capabilities for accurate extraction
- **Language Detection**: Auto-detect source language or specify explicitly
- **Bidirectional Cards**: Creates cards for both directions (e.g., German → French and French → German)
- **Validation**: Interactive validation with warnings for suspicious entries
- **Flexible**: Supports multiple language pairs and custom note types

## Prerequisites

1. **Python 3.10+**
2. **Anki** desktop application running
3. **AnkiConnect** add-on installed (add-on code: `2055492159`)
4. **Anthropic API key** for Claude vision

### Installing AnkiConnect

1. Open Anki
2. Go to Tools → Add-ons → Get Add-ons
3. Enter code: `2055492159`
4. Restart Anki

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/AnkiVocabularyImport.git
cd AnkiVocabularyImport

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Configuration

### API Key

The API key can be provided in several ways (in order of priority):

1. **Config file**: Set `anthropic_api_key` in your config file
2. **Key file**: Create a file named `anthropic-api-key` containing just the key
3. **Environment variable**: `export ANTHROPIC_API_KEY="sk-ant-..."`

```bash
# Option 1: Key file (simplest)
echo "sk-ant-..." > anthropic-api-key

# Option 2: Environment variable
export ANTHROPIC_API_KEY="sk-ant-..."
```

### Config File

Create a configuration file at `~/.anki_vocab.json` or `./.anki_vocab.json`:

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

## Usage

### Basic Usage

```bash
# Auto-detect source language, translate to French (default)
python anki_vocab.py image.jpg --deck "German::Vocabulary"

# Explicit languages
python anki_vocab.py image.jpg --deck "German::Vocabulary" --front-lang german --back-lang french

# Auto-detect source, translate to English
python anki_vocab.py image.jpg --deck "Spanish::Vocabulary" --front-lang auto --back-lang english
```

### With Options

```bash
python anki_vocab.py vocab_sheet.jpg \
  --deck "German::Vocabulary" \
  --front-lang german \
  --back-lang french \
  --tags "deutschprofis,lektion3" \
  --model "Basic (and reversed card)" \
  --dry-run \
  --output vocab.csv
```

### Utility Commands

```bash
# List available decks
python anki_vocab.py --list-decks

# Test AnkiConnect connection
python anki_vocab.py --check-connection
```

## CLI Arguments

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `image` | Yes* | - | Path to vocabulary image |
| `--deck` | Yes* | - | Target Anki deck name |
| `--front-lang` | No | "auto" | Language for card front |
| `--back-lang` | No | "french" | Language for translations |
| `--tags` | No | [] | Comma-separated tags |
| `--model` | No | "Basic (and reversed card)" | Anki note type |
| `--dry-run` | No | False | Extract only, don't import |
| `--output` | No | None | Save CSV to file |
| `--skip-validation` | No | False | Skip interactive prompts |
| `--list-decks` | No | - | List decks and exit |
| `--check-connection` | No | - | Test connection and exit |

*Not required when using `--list-decks` or `--check-connection`

## Supported Languages

German, French, English, Spanish, Italian, Portuguese, Dutch, Russian, Chinese, Japanese, Arabic, Korean, Polish, Turkish, Swedish, Norwegian, Danish, Finnish, Greek, Hebrew, and more.

Use `auto` for automatic detection.

## Example Output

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

⚠️  Validation warnings:
  Line 15: Back entry looks suspicious: very short (1 chars)
   Content: ja → y
   Keep? [y/n/e(dit)] y

Proceed with import to 'German::Vocabulary'? [Y/n] y

📤 Importing to Anki...
✅ Added 24 new cards (both directions: German ↔ French)
⏭️  Skipped 1 duplicate

Done! Cards added to "German::Vocabulary"
```

## Development

### Setup

```bash
# Install dev dependencies
pip install -r requirements-dev.txt

# Run tests
pytest tests/ -v

# Run only unit tests (no Anki required)
pytest tests/test_csv_validator.py -v

# Run integration tests (requires Anki running)
pytest tests/test_anki_client.py tests/test_integration.py -v
```

### Project Structure

```
AnkiVocabularyImport/
├── anki_vocab.py          # Main CLI entry point
├── claude_extractor.py    # Claude API image processing
├── csv_validator.py       # CSV validation logic
├── anki_client.py         # AnkiConnect API wrapper
├── config.py              # Configuration handling
├── tests/
│   ├── conftest.py        # Pytest fixtures
│   ├── test_csv_validator.py
│   ├── test_anki_client.py
│   └── test_integration.py
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

### Testing Guidelines

- Tests use temporary decks named `ankivocab-test-<timestamp>`
- Test decks are automatically cleaned up after tests
- Unit tests (`test_csv_validator.py`) don't require Anki
- Integration tests require Anki running with AnkiConnect

## Troubleshooting

### "Cannot connect to Anki"

1. Make sure Anki is running
2. Verify AnkiConnect is installed (Tools → Add-ons)
3. Check AnkiConnect is listening on port 8765

### "API key not found"

Set your Anthropic API key via:
- Environment variable: `export ANTHROPIC_API_KEY="sk-ant-..."`
- Config file: `~/.anki_vocab.json`

### "Deck not found"

Run `python anki_vocab.py --list-decks` to see available decks.
Deck names are case-sensitive and may include hierarchy (e.g., "German::Vocabulary").

## License

MIT License

## Contributing

Contributions are welcome! Please ensure tests pass before submitting PRs.

```bash
# Run all tests
pytest tests/ -v

# Check for linting issues
python -m py_compile *.py
```

