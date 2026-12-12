package runtime

// ToolResult is the neutral result returned by Cognara-controlled tools.
type ToolResult struct {
	Success bool
	Output  string
}
