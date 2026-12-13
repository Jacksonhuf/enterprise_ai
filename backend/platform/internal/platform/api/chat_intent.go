package api

import (
	"regexp"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

var (
	greetingQuery = regexp.MustCompile(`^(你好|您好|嗨|哈喽|hi|hello)[!！。,.，\s]*$`)
	identityQuery = regexp.MustCompile(`^(你是谁|你是什么|介绍一下你|你能做什么|你可以做什么)[?？!！。\s]*$`)
	thanksQuery   = regexp.MustCompile(`^(谢谢|多谢|thanks|thank you)[!！。,.，\s]*$`)
	queryAction   = regexp.MustCompile(`查询|查一下|核算|计算|分析|看看`)
	// Follow-ups that explain or restate a prior authorized turn without requiring a new execution.
	followUpQuery = regexp.MustCompile(`上一轮|刚才|本次|上述|这个结果|该结果|结果|来源|依据|限制|缺口最大|怎么算|如何计算|怎么计算|如何算出|怎么得出|怎么得到|计算过程|计算公式|口径|公式|解释一下|为什么是`)
)

func deterministicChatReply(query string, release app.Release) (string, bool) {
	normalized := strings.ToLower(strings.TrimSpace(query))
	switch {
	case greetingQuery.MatchString(normalized):
		return "你好！我是" + release.Config.Basic.Name + "。请直接描述需要查询的业务对象和问题。", true
	case identityQuery.MatchString(normalized):
		description := strings.TrimSpace(release.Config.Basic.Description)
		if description == "" {
			description = "负责当前应用的业务查询与分析"
		}
		return "我是" + release.Config.Basic.Name + "，" + description + "。", true
	case thanksQuery.MatchString(normalized):
		return "不客气。如需继续核对，请告诉我新的业务对象或问题。", true
	}
	if missingServiceInput(query) {
		return "请明确订单号和目标数量，例如：查询 SO1002、目标数量 350 的补货缺口。本轮未执行服务调用。", true
	}
	return "", false
}

func missingServiceInput(query string) bool {
	if orderPattern.MatchString(query) && qtyPattern.MatchString(query) {
		return false
	}
	normalized := strings.ToLower(query)
	return strings.Contains(normalized, "补货") &&
		(strings.Contains(normalized, "缺口") || strings.Contains(normalized, "库存")) &&
		queryAction.MatchString(normalized)
}

func historyFollowUp(query string, messages []app.Message) bool {
	if !followUpQuery.MatchString(strings.ToLower(query)) {
		return false
	}
	for index := len(messages) - 1; index >= 0; index-- {
		if priorAuthorizedEvidence(messages[index]) {
			return true
		}
	}
	return false
}

// priorAuthorizedEvidence reports whether an assistant turn already carries
// authorized execution evidence that a follow-up may restate without a new tool call.
// Resources may be empty on some persisted model turns that still have ExecutionID/Result
// (see issue #464); those still count as prior evidence.
func priorAuthorizedEvidence(message app.Message) bool {
	if message.Role != "assistant" || message.AuthorizationProfile != 1 {
		return false
	}
	if len(message.Resources) > 0 {
		return true
	}
	if strings.TrimSpace(message.ExecutionID) != "" {
		return true
	}
	return len(message.Result) > 0
}
