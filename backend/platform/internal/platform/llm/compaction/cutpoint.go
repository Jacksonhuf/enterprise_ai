package compaction

import agenttoken "github.com/Tencent/WeKnora/internal/platform/llm/token"

type CutPoint struct {
	FirstKeptIdx int
	TurnStartIdx int
	IsSplitTurn  bool
}

func isCutPointMessage(message *Message) bool {
	return message != nil && message.Role != "tool"
}

func isTurnStartMessage(message *Message) bool {
	return message != nil && message.Role == "user"
}

func historyStart(messages []Message) int {
	if len(messages) > 0 && messages[0].Role == "system" {
		return 1
	}
	return 0
}

func FindCutPoint(messages []Message, start, keepRecentTokens int, estimator *agenttoken.Estimator) CutPoint {
	if start < 0 {
		start = 0
	}
	cutPoints := make([]int, 0, len(messages))
	for i := start; i < len(messages); i++ {
		if isCutPointMessage(&messages[i]) {
			cutPoints = append(cutPoints, i)
		}
	}
	if len(cutPoints) == 0 {
		return CutPoint{FirstKeptIdx: start, TurnStartIdx: -1}
	}
	cut := cutPoints[len(cutPoints)-1]
	accumulated := 0
	for i := len(messages) - 1; i >= start; i-- {
		accumulated += estimator.EstimateMessage(&messages[i])
		if accumulated > keepRecentTokens {
			break
		}
		if isCutPointMessage(&messages[i]) {
			cut = i
		}
	}
	if isTurnStartMessage(&messages[cut]) {
		return CutPoint{FirstKeptIdx: cut, TurnStartIdx: -1}
	}
	turnStart := findTurnStartIdx(messages, cut, start)
	return CutPoint{FirstKeptIdx: cut, TurnStartIdx: turnStart, IsSplitTurn: turnStart >= 0}
}

func findTurnStartIdx(messages []Message, entryIdx, start int) int {
	for i := entryIdx; i >= start; i-- {
		if isTurnStartMessage(&messages[i]) {
			return i
		}
	}
	return -1
}
