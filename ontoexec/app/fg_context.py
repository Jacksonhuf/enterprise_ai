"""Request-local F/G authorization; never trust user-supplied principal fields."""
from contextvars import ContextVar

authorization = ContextVar("fg_authorization", default=None)

# Set only by E while dispatching an authorized service step, never by input.
planning_service_step = ContextVar("planning_service_step", default=None)
