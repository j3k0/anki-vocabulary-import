"""
Claude API image processing for Anki Vocabulary Import Tool.

Uses Claude's vision capabilities to extract vocabulary from images
and optionally detect the source language.
"""

import base64
import mimetypes
from pathlib import Path
from typing import Optional, Tuple

import anthropic


class ClaudeExtractorError(Exception):
    """Base exception for Claude extractor errors."""
    pass


class APIKeyError(ClaudeExtractorError):
    """Raised when API key is missing or invalid."""
    pass


class ImageError(ClaudeExtractorError):
    """Raised when there's an issue with the image."""
    pass


class ExtractionError(ClaudeExtractorError):
    """Raised when vocabulary extraction fails."""
    pass


# Supported languages with their display names
SUPPORTED_LANGUAGES = {
    "german": "German",
    "french": "French", 
    "english": "English",
    "spanish": "Spanish",
    "italian": "Italian",
    "portuguese": "Portuguese",
    "dutch": "Dutch",
    "russian": "Russian",
    "chinese": "Chinese",
    "japanese": "Japanese",
    "arabic": "Arabic",
    "korean": "Korean",
    "polish": "Polish",
    "turkish": "Turkish",
    "swedish": "Swedish",
    "norwegian": "Norwegian",
    "danish": "Danish",
    "finnish": "Finnish",
    "greek": "Greek",
    "hebrew": "Hebrew",
}


def get_language_display(lang: str) -> str:
    """
    Get the display name for a language.
    
    Args:
        lang: Language code (lowercase)
    
    Returns:
        Display name (capitalized)
    """
    return SUPPORTED_LANGUAGES.get(lang.lower(), lang.capitalize())


def load_image_as_base64(image_path: str) -> Tuple[str, str]:
    """
    Load an image file and encode it as base64.
    
    Args:
        image_path: Path to the image file
    
    Returns:
        Tuple of (base64_data, media_type)
    
    Raises:
        ImageError: If image cannot be loaded or is unsupported
    """
    path = Path(image_path)
    
    if not path.exists():
        raise ImageError(f"Image file not found: {image_path}")
    
    # Determine media type
    mime_type, _ = mimetypes.guess_type(str(path))
    if mime_type not in ("image/jpeg", "image/png", "image/gif", "image/webp"):
        raise ImageError(
            f"Unsupported image format: {mime_type}. "
            "Supported formats: JPEG, PNG, GIF, WebP"
        )
    
    # Check file size (Claude has limits)
    file_size = path.stat().st_size
    max_size = 20 * 1024 * 1024  # 20MB
    if file_size > max_size:
        raise ImageError(
            f"Image too large: {file_size / 1024 / 1024:.1f}MB. "
            f"Maximum size: {max_size / 1024 / 1024:.0f}MB"
        )
    
    # Read and encode
    with open(path, "rb") as f:
        image_data = f.read()
    
    base64_data = base64.standard_b64encode(image_data).decode("utf-8")
    
    return base64_data, mime_type


class ClaudeExtractor:
    """
    Extracts vocabulary from images using Claude's vision capabilities.
    """
    
    DEFAULT_MODEL = "claude-sonnet-4-20250514"
    
    def __init__(self, api_key: str, model: Optional[str] = None):
        """
        Initialize the Claude extractor.
        
        Args:
            api_key: Anthropic API key
            model: Optional model name override
        
        Raises:
            APIKeyError: If API key is not provided
        """
        if not api_key:
            raise APIKeyError(
                "Anthropic API key is required.\n"
                "Set it via:\n"
                "  1. Environment variable: ANTHROPIC_API_KEY\n"
                "  2. Config file: ~/.anki_vocab.json (anthropic_api_key field)\n"
                "  3. Get a key at: https://console.anthropic.com/"
            )
        
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model or self.DEFAULT_MODEL
    
    def detect_language(self, image_path: str) -> str:
        """
        Detect the primary language being taught in a vocabulary sheet.
        
        Args:
            image_path: Path to the vocabulary image
        
        Returns:
            Detected language name (lowercase, e.g., "german")
        
        Raises:
            ImageError: If image cannot be loaded
            ExtractionError: If language detection fails
        """
        base64_data, media_type = load_image_as_base64(image_path)
        
        prompt = (
            "Analyze this image of a vocabulary sheet. "
            "What is the PRIMARY language of the vocabulary being taught "
            "(the words/phrases to learn, not the translations)?\n\n"
            "Respond with ONLY the language name in lowercase, "
            'e.g.: "german", "spanish", "english"'
        )
        
        try:
            message = self.client.messages.create(
                model=self.model,
                max_tokens=50,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": base64_data,
                                },
                            },
                            {
                                "type": "text",
                                "text": prompt,
                            },
                        ],
                    }
                ],
            )
        except anthropic.AuthenticationError:
            raise APIKeyError(
                "Invalid Anthropic API key. Please check your configuration."
            )
        except anthropic.RateLimitError:
            raise ExtractionError(
                "Rate limit exceeded. Please wait a moment and try again."
            )
        except anthropic.APIError as e:
            raise ExtractionError(f"API error: {e}")
        
        # Extract and clean the response
        response_text = message.content[0].text.strip().lower()
        
        # Clean up response (remove quotes, extra text)
        response_text = response_text.strip('"\'')
        
        # Validate it looks like a language
        if len(response_text) > 20 or " " in response_text:
            # Response seems wrong, try to extract first word
            response_text = response_text.split()[0] if response_text.split() else "unknown"
        
        return response_text
    
    def extract_vocabulary(
        self,
        image_path: str,
        front_lang: str,
        back_lang: str,
    ) -> str:
        """
        Extract vocabulary from an image.
        
        Args:
            image_path: Path to the vocabulary image
            front_lang: Source language for flashcard fronts
            back_lang: Target language for translations
        
        Returns:
            CSV string with semicolon-delimited vocabulary entries
        
        Raises:
            ImageError: If image cannot be loaded
            ExtractionError: If extraction fails
        """
        base64_data, media_type = load_image_as_base64(image_path)
        
        front_display = get_language_display(front_lang)
        back_display = get_language_display(back_lang)
        back_upper = back_display.upper()
        
        prompt = self._build_extraction_prompt(
            front_lang=front_lang,
            front_display=front_display,
            back_display=back_display,
            back_upper=back_upper,
        )
        
        try:
            message = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": base64_data,
                                },
                            },
                            {
                                "type": "text",
                                "text": prompt,
                            },
                        ],
                    }
                ],
            )
        except anthropic.AuthenticationError:
            raise APIKeyError(
                "Invalid Anthropic API key. Please check your configuration."
            )
        except anthropic.RateLimitError:
            raise ExtractionError(
                "Rate limit exceeded. Please wait a moment and try again."
            )
        except anthropic.APIError as e:
            raise ExtractionError(f"API error: {e}")
        
        csv_content = message.content[0].text.strip()
        
        # Clean up potential markdown formatting
        if csv_content.startswith("```"):
            lines = csv_content.split("\n")
            # Remove first and last lines (```csv and ```)
            lines = [l for l in lines if not l.startswith("```")]
            csv_content = "\n".join(lines)
        
        return csv_content
    
    def _build_extraction_prompt(
        self,
        front_lang: str,
        front_display: str,
        back_display: str,
        back_upper: str,
    ) -> str:
        """Build the vocabulary extraction prompt."""
        
        # Language-specific noun examples
        noun_examples = {
            "german": 'der Turm, die Türme" for German, "el libro, los libros',
            "spanish": 'el libro, los libros" for Spanish, "der Turm, die Türme',
            "french": 'le livre, les livres" for French, "der Turm, die Türme',
            "italian": 'il libro, i libri" for Italian, "der Turm, die Türme',
        }
        
        noun_example = noun_examples.get(
            front_lang.lower(),
            'the article and plural if shown'
        )
        
        # Build example based on languages
        if front_lang.lower() == "german" and back_display.lower() == "french":
            example = """Example output format for German → French:
der Turm, die Türme;la tour, les tours
Skateboard fahren, fährt, ist gefahren;faire du skateboard
denken, denkt, hat gedacht;penser
noch nicht;pas encore"""
        elif front_lang.lower() == "spanish":
            example = f"""Example output format for Spanish → {back_display}:
el libro, los libros;the book / le livre
hablar, habla, ha hablado;to speak / parler"""
        else:
            example = f"""Example output format:
vocabulary word;translation in {back_display}"""
        
        return f"""You are a vocabulary extraction assistant. Analyze this image of a {front_display} vocabulary sheet and extract all vocabulary entries.

Output a CSV with exactly two columns:
- Column 1: {front_display} word or phrase (include article for nouns if applicable, e.g., "{noun_example}" for Spanish)
- Column 2: {back_display} translation

Rules:
1. For nouns, include the article and plural form as shown (e.g., "der Wunsch, die Wünsche" for German)

2. CRITICAL - For verbs, you MUST include ALL conjugation forms shown in the image. NEVER omit any forms!
   - German verbs typically show: Infinitiv, Präsens (3rd person), Perfekt
   - Example: "denken, denkt, hat gedacht" - include ALL THREE forms exactly as shown
   - Example: "fahren, fährt, ist gefahren" - include ALL THREE forms exactly as shown
   - If the image shows "schenken, schenkt, hat geschenkt", output exactly that - do NOT simplify to just "schenken"
   - These conjugation forms are essential for learning - students MUST memorize them

3. Translate to {back_upper}, not any other language (even if the source shows translations in a different language)
4. One vocabulary entry per line
5. Use semicolon (;) as delimiter (to avoid conflicts with commas in text)
6. Do not include headers
7. Do not include empty lines
8. Escape any semicolons within the text by doubling them (;;)
9. This will be used for flashcards - the user needs to learn vocabulary BOTH ways ({front_display} → {back_display} and {back_display} → {front_display}), so ensure translations are accurate and complete.
10. Copy the source language text EXACTLY as it appears in the image, preserving all grammatical information.

Output ONLY the CSV content, no explanations or markdown formatting.

{example}"""

