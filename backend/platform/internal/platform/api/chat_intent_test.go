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

func TestHistoryFollowUpAllowsCalculationExplanation(t *testing.T) {
	prior := app.Message{
		Role: "assistant", AuthorizationProfile: 1,
		ExecutionID: "exe_prior", Result: []byte(`{"status":"SUCCESS"}`),
	}
	withResources := app.Message{
		Role: "assistant", AuthorizationProfile: 1,
		Resources: []app.ResourceUse{{Type: "ASSET", ID: "chip-gap-metric", Action: "execution.invoke"}},
	}
	for _, query := range []string{
		"你怎么计算出来的",
		"怎么算的？",
		"如何计算的",
		"计算口径是什么",
		"依据是什么",
		"这个结果的来源与限制",
	} {
		if !historyFollowUp(query, []app.Message{prior}) {
			t.Fatalf("query %q should allow history follow-up with execution evidence", query)
		}
		if !historyFollowUp(query, []app.Message{withResources}) {
			t.Fatalf("query %q should allow history follow-up with resources", query)
		}
	}
	if historyFollowUp("你怎么计算出来的", nil) {
		t.Fatal("follow-up without prior evidence must stay closed")
	}
	if historyFollowUp("SO1002需求增加到350后，有多少物料缺口？", []app.Message{prior}) {
		t.Fatal("new business query must not be treated as history follow-up")
	}
	unauthorized := app.Message{Role: "assistant", AuthorizationProfile: 0, ExecutionID: "exe_x"}
	if historyFollowUp("你怎么计算出来的", []app.Message{unauthorized}) {
		t.Fatal("unauthorized prior assistant must not unlock follow-up")
	}
}
