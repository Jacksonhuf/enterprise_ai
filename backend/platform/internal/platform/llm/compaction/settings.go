package compaction

import agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"

const (
	DefaultReserveTokens    = 16384
	DefaultKeepRecentTokens = 20000
)

type Settings struct {
	Enabled          bool
	MaxContextTokens int
	ReserveTokens    int
	KeepRecentTokens int
	MaxSummaryTokens int
}

func (s Settings) Normalize() Settings {
	if s.ReserveTokens <= 0 {
		s.ReserveTokens = DefaultReserveTokens
	}
	if s.KeepRecentTokens <= 0 {
		s.KeepRecentTokens = DefaultKeepRecentTokens
	}
	if s.MaxContextTokens > 0 {
		usable := s.MaxContextTokens - s.ReserveTokens
		if quarter := usable / 4; quarter > 0 && s.KeepRecentTokens > quarter {
			s.KeepRecentTokens = quarter
		}
	}
	return s
}

func (s Settings) Threshold() int {
	if s.MaxContextTokens <= 0 {
		return 0
	}
	return max(s.MaxContextTokens-s.ReserveTokens, 1)
}

func (s Settings) ShouldCompact(contextTokens int) bool {
	threshold := s.Threshold()
	return s.Enabled && threshold > 0 && contextTokens > threshold
}

func (s Settings) SummaryBudget() int {
	budget := s.ReserveTokens * 4 / 5
	if s.MaxSummaryTokens > 0 && s.MaxSummaryTokens < budget {
		budget = s.MaxSummaryTokens
	}
	if s.KeepRecentTokens > 0 && s.KeepRecentTokens < budget {
		budget = s.KeepRecentTokens
	}
	return max(budget, 1024)
}

func (s Settings) summarizerInputBudget(
	estimator *agenttoken.Estimator, previousSummary string, maxTokens int,
) int {
	if s.MaxContextTokens <= 0 {
		return 0
	}
	fixed := maxTokens + summarizerPromptTokens(estimator) + estimator.EstimateString(previousSummary)
	return max((s.MaxContextTokens-fixed)*9/10, 1)
}

func summarizerPromptTokens(estimator *agenttoken.Estimator) int {
	instructions := max(
		estimator.EstimateString(initialSummarizationInstructions),
		estimator.EstimateString(updateSummarizationInstructions),
		estimator.EstimateString(turnPrefixInstructions),
	)
	return estimator.EstimateString(summarizationSystemPrompt) + instructions + summarizerPromptSlack
}

const summarizerPromptSlack = 256

func (s Settings) turnPrefixBudget() int {
	return max(s.SummaryBudget()/2, 512)
}
