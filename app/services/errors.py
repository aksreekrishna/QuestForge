"""Typed LLM failures. The API layer maps each to an HTTP status and a safe message."""


class LLMError(Exception):
    status = 502
    code = "ai_error"
    message = "The AI service returned an error."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.message
        super().__init__(self.message)


class LLMUnavailable(LLMError):
    status = 503
    code = "ai_unavailable"
    message = "The AI service is temporarily unavailable. Please try again shortly."


class LLMInvalidOutput(LLMError):
    status = 502
    code = "ai_invalid_output"
    message = "The AI could not produce a valid quest. Try rephrasing the theme."


class LLMProviderError(LLMError):
    status = 502
    code = "ai_provider_error"
    message = "The AI provider rejected the request. Check server configuration."
