package compaction

import "strings"

const fallbackOmission = "[Earlier context omitted to keep the fallback summary within its token budget.]"

func (c *Compactor) fallbackHistory(preparation *Preparation) string {
	budget := c.settings.SummaryBudget()
	previous := preparation.PreviousSummary
	archive := rawArchive(preparation.MessagesToSummarize, budget, c.estimator)
	if combined := joinNonEmpty(previous, archive); c.estimator.EstimateString(combined) <= budget {
		return combined
	}
	previous = fitFallbackText(previous, func(text string) bool {
		return c.estimator.EstimateString(text) <= budget/2
	}, false)
	prefix := joinNonEmpty(previous, fallbackOmission)
	archive = fitFallbackText(archive, func(text string) bool {
		return c.estimator.EstimateString(joinNonEmpty(prefix, text)) <= budget
	}, true)
	return joinNonEmpty(prefix, archive)
}

func fitFallbackText(text string, fits func(string) bool, keepEnd bool) string {
	if fits(text) {
		return text
	}
	runes := []rune(text)
	part := func(length int) string {
		if keepEnd {
			return string(runes[len(runes)-length:])
		}
		return string(runes[:length])
	}
	low, high := 0, len(runes)
	for low < high {
		middle := low + (high-low+1)/2
		if fits(part(middle)) {
			low = middle
		} else {
			high = middle - 1
		}
	}
	return part(low)
}

func withoutControlBlocks(summary string) string {
	return strings.TrimSpace(summary)
}
