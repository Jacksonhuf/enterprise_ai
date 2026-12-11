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
	followUpQuery = regexp.MustCompile(`上一轮|刚才|本次|上述|这个结果|该结果|结果|来源|依据|限制|缺口最大`)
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
		message := messages[index]
		if message.Role == "assistant" && len(message.Resources) > 0 {
			return true
		}
	}
	return false
}
