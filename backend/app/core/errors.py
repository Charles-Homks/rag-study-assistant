class AppError(Exception):
    """Base class for errors that should reach the client with a clear message."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(AppError):
    status_code = 404


class UnsupportedFile(AppError):
    status_code = 415


class LLMNotConfigured(AppError):
    """No language model is configured. Retrieval still works; generation does not."""

    status_code = 503


class LLMError(AppError):
    """The configured language model failed (bad key, quota, network)."""

    status_code = 502
