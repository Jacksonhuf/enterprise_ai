"""Internal errors only; no HTTP mapping or caller-supplied error details."""


class InternalCallError(Exception):
    """An internal call could not complete."""


class InvalidSecurityContext(InternalCallError):
    def __init__(self):
        super().__init__("Invalid security context")


class AuthorizationDenied(InternalCallError):
    def __init__(self):
        super().__init__("Authorization denied")
