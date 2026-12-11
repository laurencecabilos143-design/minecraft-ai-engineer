"""Safe HTTP-facing errors for the mobile control API."""

from __future__ import annotations

from mcai.errors import MobileError


class ApiError(MobileError):
    """An error that can be returned to an authenticated API client."""

    def __init__(self, message: str, *, status: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.status = status
        self.code = code


class AuthenticationError(ApiError):
    def __init__(self, message: str = "authentication required"):
        super().__init__(message, status=401, code="authentication_required")


class ForbiddenError(ApiError):
    def __init__(self, message: str = "request forbidden", *, code: str = "forbidden"):
        super().__init__(message, status=403, code=code)


class NotFoundError(ApiError):
    def __init__(self, message: str = "not found"):
        super().__init__(message, status=404, code="not_found")


class ConflictError(ApiError):
    def __init__(self, message: str, *, code: str = "conflict"):
        super().__init__(message, status=409, code=code)


class PayloadTooLargeError(ApiError):
    def __init__(self, message: str = "request body is too large"):
        super().__init__(message, status=413, code="payload_too_large")


class UnsupportedMediaTypeError(ApiError):
    def __init__(self, message: str = "content type must be application/json"):
        super().__init__(message, status=415, code="unsupported_media_type")


class RateLimitError(ApiError):
    def __init__(self, message: str = "too many requests"):
        super().__init__(message, status=429, code="rate_limited")
