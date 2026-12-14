"""Application errors that map to a stable API error code and HTTP status."""


class NeneBotError(Exception):
    """Base class: carries the error `code` and `status_code` sent to clients."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "nenebot_error",
        status_code: int = 500,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class AuthenticationError(NeneBotError):
    """A protected endpoint was called without a valid API token."""

    def __init__(self, message: str = "Valid API token required.") -> None:
        super().__init__(message, code="auth_required", status_code=401)


class LLMTimeoutError(NeneBotError):
    """The LLM provider stopped sending output for too long."""

    def __init__(self, message: str = "LLM provider timed out.") -> None:
        super().__init__(message, code="llm_timeout", status_code=504)


class LLMProviderUnavailableError(NeneBotError):
    """The LLM provider failed (network, auth, quota or server error)."""

    def __init__(self, message: str = "LLM provider unavailable.") -> None:
        super().__init__(message, code="llm_unavailable", status_code=503)
