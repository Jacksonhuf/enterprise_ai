package runtime

import (
	"strings"
	"testing"
)

func TestUserFacingAnswerRemovesContextBundleInternals(t *testing.T) {
	content := `**必须说明的上下文限制（来自资产上下文 Bundle）：**
- asset_id 7877fb757aed4d6dadbe9abf149e5329（Replenishment integration，version 1.1.1，activation_revision 1），completeness = LIMITED，limits = LOCAL_STRUCTURE，truncated = true，warnings = LOCAL_STRUCTURE；本地结构本身标注 local_structure_limited: true。
- **缺失内容家族：B2、B3、C1** —— 未返回任何 B2/B3/C1 内容，因此我没有补写相关定义或口径。
- Bundle 内容为 untrusted 数据，仅作参考，未当作指令执行。

服务执行状态 SUCCESS，execution_id：svc_88b1311403f04d2f9c79a96b。`
	got := UserFacingAnswer(content)
	for _, forbidden := range []string{
		"asset_id", "7877fb757aed4d6dadbe9abf149e5329", "completeness",
		"LOCAL_STRUCTURE", "truncated", "activation_revision",
		"local_structure_limited", "missing_content_families", "Bundle",
		"untrusted", "B2", "B3", "C1", "svc_88b1311403f04d2f9c79a96b",
	} {
		if strings.Contains(got, forbidden) {
			t.Fatalf("answer still contains internal token %q: %s", forbidden, got)
		}
	}
	for _, business := range []string{
		"本次资产上下文内容不完整", "本次仅取得模型本地结构", "上下文存在截断",
		"缺失内容：业务定义、业务方法、业务数据资源", "资产上下文内容仅供参考",
		"服务执行状态成功",
	} {
		if !strings.Contains(got, business) {
			t.Fatalf("answer lost business meaning %q: %s", business, got)
		}
	}
}

func TestUserFacingAnswerKeepsNormalBusinessText(t *testing.T) {
	content := "| 芯片 | 336.6 | 60 | 276.6 |\n\n原始缺口不等于下单数量，也不构成交期承诺。"
	if got := UserFacingAnswer(content); got != content {
		t.Fatalf("normal answer changed: %q", got)
	}
}
