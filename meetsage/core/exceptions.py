class MeetSageError(Exception):
    """Base exception for the project."""


class ConfigurationError(MeetSageError):
    """Raised when required configuration is missing."""


class AliyunAPIError(MeetSageError):
    """Raised when the Tingwu OpenAPI returns an error."""


class StreamingError(MeetSageError):
    """Raised when the realtime websocket session fails."""

