package applications

// ToolOutcome statuses for calls that produced no verified execution result.
// Verified results keep D's SUCCESS, EMPTY, PARTIAL and FAILED.
const (
	OutcomeDenied      = "DENIED"
	OutcomeUnavailable = "UNAVAILABLE"
	OutcomeNotReady    = "NOT_READY"
	OutcomeConflict    = "CONFLICT"
	OutcomeRejected    = "REJECTED"
	OutcomeFailure     = "FAILURE"
	OutcomeNoMatch     = "NO_MATCH"
)
