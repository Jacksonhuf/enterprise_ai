package api

import (
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestDeterministicChatReplyKeepsConversationOutOfBusinessGate(t *testing.T) {
	release := app.Release{Config: app.Config{
		Basic: app.Basic{Name: "渠道补货助手", Description: "核对订单需求与补货缺口"},
	}}
	for _, query := range []string{"你好", "您好！", "你是谁？", "你能做什么", "谢谢"} {
		reply, ok := deterministicChatReply(query, release)
		if !ok || reply == "" {
			t.Fatalf("query %q was not handled", query)
		}
	}
}

func TestMissingServiceInputDoesNotReuseHistoricalParameters(t *testing.T) {
	release := app.Release{Config: app.Config{
		Basic: app.Basic{Name: "渠道补货助手", Description: "核对订单需求与补货缺口"},
	}}
	for _, query := range []string{"查一下补货缺口", "查询补货库存缺口"} {
		reply, ok := deterministicChatReply(query, release)
		if !ok || !strings.Contains(reply, "请明确订单号和目标数量") {
			t.Fatalf("query %q was not clarified: %q", query, reply)
		}
	}
	for _, query := range []string{
		"查询 SO1002、目标数量350的补货缺口",
		"缺口最大的物料是什么",
		"查看本次计算的来源与限制",
	} {
		if _, ok := deterministicChatReply(query, release); ok {
			t.Fatalf("query %q was incorrectly intercepted", query)
		}
	}
}
