"""Domain-specific exceptions and CLI exit codes."""


class AlertBusError(Exception):
    """Base exception for expected application errors."""


class ValidationError(AlertBusError):
    """The alert payload is invalid."""


class ConfigurationError(AlertBusError):
    """Local machine configuration is missing or invalid."""


class SecretStorageError(AlertBusError):
    """The bot token cannot be read from or written to the secret store."""


class TelegramError(AlertBusError):
    """Base exception for Telegram API errors."""


class TelegramPermanentError(TelegramError):
    """Telegram rejected the request and retrying will not help."""


class TelegramTemporaryError(TelegramError):
    """Telegram or the network is temporarily unavailable."""


EXIT_OK = 0
EXIT_INVALID_INPUT = 2
EXIT_CONFIGURATION = 3
EXIT_TELEGRAM_PERMANENT = 4
EXIT_TELEGRAM_TEMPORARY = 5
EXIT_INTERNAL = 10

