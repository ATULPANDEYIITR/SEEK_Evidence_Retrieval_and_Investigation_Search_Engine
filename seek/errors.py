"""Domain exceptions exposed by SEEK services."""

class SeekError(Exception):
    """Base class for expected application errors."""

class ValidationError(SeekError):
    """Raised when an input violates a domain constraint."""

class NotFoundError(SeekError):
    """Raised when a requested domain object does not exist."""

class IntegrityError(SeekError):
    """Raised when stored integrity checks fail."""
