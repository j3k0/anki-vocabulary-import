"""
Configuration handling for Anki Vocabulary Import Tool.

Supports loading configuration from:
1. ~/.anki_vocab.json (user home directory)
2. ./.anki_vocab.json (current directory - takes precedence)
3. anthropic-api-key file (in current directory or project root)
4. Environment variables (ANTHROPIC_API_KEY)
"""

import json
import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List


# Default configuration values
DEFAULTS = {
    "anthropic_api_key": None,
    "default_deck": None,
    "default_front_lang": "auto",
    "default_back_lang": "french",
    "default_tags": [],
    "default_model": "Basic (and reversed card)",
    "anki_connect_url": "http://localhost:8765",
}


@dataclass
class Config:
    """Configuration container for the application."""
    
    anthropic_api_key: Optional[str] = None
    default_deck: Optional[str] = None
    default_front_lang: str = "auto"
    default_back_lang: str = "french"
    default_tags: List[str] = field(default_factory=list)
    default_model: str = "Basic (and reversed card)"
    anki_connect_url: str = "http://localhost:8765"
    
    def validate(self) -> List[str]:
        """
        Validate the configuration.
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        if not self.anki_connect_url:
            errors.append("anki_connect_url cannot be empty")
        
        if not self.default_model:
            errors.append("default_model cannot be empty")
        
        if self.default_front_lang and self.default_front_lang != "auto":
            # Basic validation - just check it's a reasonable string
            if len(self.default_front_lang) < 2:
                errors.append("default_front_lang must be at least 2 characters or 'auto'")
        
        if self.default_back_lang:
            if len(self.default_back_lang) < 2:
                errors.append("default_back_lang must be at least 2 characters")
        
        return errors
    
    def get_api_key(self) -> Optional[str]:
        """
        Get the Anthropic API key from various sources.
        
        Priority order:
        1. Config file (anthropic_api_key field)
        2. anthropic-api-key file in current directory
        3. anthropic-api-key file in script directory
        4. Environment variable (ANTHROPIC_API_KEY)
        
        Returns:
            API key string or None if not configured
        """
        # Config file takes highest precedence
        if self.anthropic_api_key:
            return self.anthropic_api_key
        
        # Check for anthropic-api-key file in current directory
        key_file = Path("anthropic-api-key")
        if key_file.exists():
            return key_file.read_text().strip()
        
        # Check for anthropic-api-key file in script directory
        script_dir = Path(__file__).parent
        key_file = script_dir / "anthropic-api-key"
        if key_file.exists():
            return key_file.read_text().strip()
        
        # Fall back to environment variable
        return os.environ.get("ANTHROPIC_API_KEY")
    
    def has_api_key(self) -> bool:
        """Check if an API key is available."""
        return self.get_api_key() is not None


def find_config_file() -> Optional[Path]:
    """
    Find the configuration file.
    
    Search order:
    1. ./.anki_vocab.json (current directory)
    2. ~/.anki_vocab.json (home directory)
    
    Returns:
        Path to config file if found, None otherwise
    """
    # Check current directory first
    local_config = Path(".anki_vocab.json")
    if local_config.exists():
        return local_config
    
    # Check home directory
    home_config = Path.home() / ".anki_vocab.json"
    if home_config.exists():
        return home_config
    
    return None


def load_config(config_path: Optional[str] = None) -> Config:
    """
    Load configuration from file and environment.
    
    Args:
        config_path: Optional explicit path to config file.
                     If not provided, searches default locations.
    
    Returns:
        Config object with loaded settings
    
    Raises:
        FileNotFoundError: If explicit config_path doesn't exist
        json.JSONDecodeError: If config file contains invalid JSON
    """
    config_data = dict(DEFAULTS)
    
    # Determine which config file to load
    if config_path:
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")
    else:
        path = find_config_file()
    
    # Load config file if found
    if path:
        with open(path, "r", encoding="utf-8") as f:
            file_data = json.load(f)
            config_data.update(file_data)
    
    # Create config object
    config = Config(
        anthropic_api_key=config_data.get("anthropic_api_key"),
        default_deck=config_data.get("default_deck"),
        default_front_lang=config_data.get("default_front_lang", DEFAULTS["default_front_lang"]),
        default_back_lang=config_data.get("default_back_lang", DEFAULTS["default_back_lang"]),
        default_tags=config_data.get("default_tags", []),
        default_model=config_data.get("default_model", DEFAULTS["default_model"]),
        anki_connect_url=config_data.get("anki_connect_url", DEFAULTS["anki_connect_url"]),
    )
    
    return config


def create_default_config(path: Optional[str] = None) -> Path:
    """
    Create a default configuration file.
    
    Args:
        path: Optional path for the config file.
              Defaults to ~/.anki_vocab.json
    
    Returns:
        Path to the created config file
    """
    if path:
        config_path = Path(path)
    else:
        config_path = Path.home() / ".anki_vocab.json"
    
    default_config = {
        "anthropic_api_key": "",
        "default_deck": "German::Vocabulary",
        "default_front_lang": "auto",
        "default_back_lang": "french",
        "default_tags": ["deutschprofis"],
        "default_model": "Basic (and reversed card)",
        "anki_connect_url": "http://localhost:8765",
    }
    
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(default_config, f, indent=2)
    
    return config_path

