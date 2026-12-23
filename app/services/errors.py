"""One kind of error for everything a person may see."""


class AppError(Exception):
    """A problem with a fixed code for programs and a plain message for people."""

    def __init__(self, status: int, code: str, message: str, **details: object) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.details = details  # extra facts for the website, never private ones


class TooManyTries(AppError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(429, "TOO_MANY_TRIES", "Too many tries. Please wait and try again.")
        self.retry_after = retry_after  # seconds
