"""Request-local F/G authorization; never trust user-supplied principal fields."""
from contextvars import ContextVar

authorization = ContextVar("fg_authorization", default=None)
