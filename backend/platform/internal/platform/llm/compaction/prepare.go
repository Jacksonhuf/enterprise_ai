package compaction

import (
	"strings"

	agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"
)

const (
	summaryPrefix = "The conversation history before this point was compacted into the following summary:\n\n<summary>\n"
	summarySuffix = "\n</summary>"
	summaryKind   = "compaction_summary"
)

type Preparation struct {
	FirstKeptIdx int

	MessagesToSummarize []Message
	TurnPrefixMessages  []Message
	IsSplitTurn         bool
	PreservedMessages   []Message

	PreviousSummary string
	TokensBefore    int
	OmittedHistory  int
	OmittedPrefix   int
	StoredTurnID    string
}

func Prepare(messages []Message, settings Settings, estimator *agenttoken.Estimator) *Preparation {
	if estimator == nil || len(messages) == 0 {
		return nil
	}
	settings = settings.Normalize()
	boundaryStart := historyStart(messages)
	previousSummary := ""
	for i := len(messages) - 1; i >= boundaryStart; i-- {
		if messages[i].Kind != summaryKind {
			continue
		}
		previousSummary = unwrapSummary(messageText(messages[i]))
		boundaryStart = i + 1
		break
	}
	if boundaryStart >= len(messages) {
		return nil
	}
	cut := FindCutPoint(messages, boundaryStart, settings.KeepRecentTokens, estimator)
	historyEnd := cut.FirstKeptIdx
	if cut.IsSplitTurn {
		historyEnd = cut.TurnStartIdx
	}
	toSummarize, preservedHistory := splitPreserved(messages, boundaryStart, historyEnd)
	var turnPrefix, preservedPrefix []Message
	if cut.IsSplitTurn {
		turnPrefix, preservedPrefix = splitPreserved(messages, cut.TurnStartIdx, cut.FirstKeptIdx)
	}
	if len(toSummarize) == 0 && len(turnPrefix) == 0 {
		return nil
	}
	preparation := &Preparation{
		FirstKeptIdx:     cut.FirstKeptIdx,
		IsSplitTurn:      cut.IsSplitTurn,
		PreviousSummary:  previousSummary,
		TokensBefore:     estimator.EstimateMessages(messages),
		PreservedMessages: append(preservedHistory, preservedPrefix...),
	}
	if len(preparation.PreservedMessages) == 0 {
		preparation.StoredTurnID = storedTurnEndingAt(messages, historyEnd)
	}
	preparation.MessagesToSummarize, preparation.OmittedHistory = fitSummarizerInput(
		toSummarize,
		settings.summarizerInputBudget(estimator, previousSummary, settings.SummaryBudget()),
		estimator,
	)
	preparation.TurnPrefixMessages, preparation.OmittedPrefix = fitSummarizerInput(
		turnPrefix,
		settings.summarizerInputBudget(estimator, "", settings.turnPrefixBudget()),
		estimator,
	)
	return preparation
}

func fitSummarizerInput(messages []Message, budget int, estimator *agenttoken.Estimator) ([]Message, int) {
	if budget <= 0 {
		return messages, 0
	}
	used := 0
	for i := len(messages) - 1; i >= 0; i-- {
		used += estimator.EstimateString(serializeConversation(messages[i : i+1]))
		if used > budget && i < len(messages)-1 {
			return messages[i+1:], i + 1
		}
	}
	return messages, 0
}

func splitPreserved(messages []Message, start, end int) ([]Message, []Message) {
	start = max(start, 0)
	end = min(end, len(messages))
	if start >= end {
		return nil, nil
	}
	kept := make([]Message, 0, end-start)
	preserved := make([]Message, 0)
	for i := start; i < end; i++ {
		if messages[i].Preserve {
			preserved = append(preserved, messages[i])
		} else {
			kept = append(kept, messages[i])
		}
	}
	return kept, preserved
}

func storedTurnEndingAt(messages []Message, end int) string {
	if end <= 0 || end > len(messages) {
		return ""
	}
	turnID := messages[end-1].TurnID
	if turnID == "" {
		return ""
	}
	if end < len(messages) && messages[end].TurnID == turnID {
		return ""
	}
	return turnID
}

func (p *Preparation) checkpoint(history string, degraded bool) *Checkpoint {
	if p == nil || p.StoredTurnID == "" || len(p.MessagesToSummarize) == 0 {
		return nil
	}
	return &Checkpoint{TurnID: p.StoredTurnID, Summary: history, Degraded: degraded}
}

// Apply rebuilds context as system prompt, summary checkpoint, preserved
// evidence/authorization messages, then the verbatim recent tail.
func Apply(messages []Message, preparation *Preparation, summary string) []Message {
	if preparation == nil {
		return append([]Message(nil), messages...)
	}
	tailStart := min(max(preparation.FirstKeptIdx, 0), len(messages))
	out := make([]Message, 0, 2+len(preparation.PreservedMessages)+len(messages)-tailStart)
	if historyStart(messages) == 1 {
		out = append(out, messages[0])
	}
	out = append(out, SummaryMessage(summary))
	out = append(out, preparation.PreservedMessages...)
	out = append(out, messages[tailStart:]...)
	return out
}

func SummaryMessage(summary string) Message {
	return Message{
		Role:    "user",
		Kind:    summaryKind,
		Content: summaryPrefix + summary + summarySuffix,
	}
}

func unwrapSummary(content string) string {
	start := strings.Index(content, "<summary>")
	if start < 0 {
		return strings.TrimSpace(content)
	}
	start += len("<summary>")
	end := strings.LastIndex(content, "</summary>")
	if end < start {
		return strings.TrimSpace(content[start:])
	}
	return strings.TrimSpace(content[start:end])
}
