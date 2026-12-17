package runtime

import (
	"regexp"
	"strings"
)

// The model may see internal tool metadata while it plans and calls tools.
// That metadata is useful for execution/evidence, but it is not user-facing
// business language. Keep the business meaning and remove identifiers,
// field names and raw enum values before the answer is stored or streamed.
var (
	internalOpaqueID           = regexp.MustCompile(`(?i)\b(?:[a-f0-9]{32}|(?:svc|exe|evd|tsk|msg|call|turn|request|grant|release|session)_[A-Za-z0-9]{6,})\b`)
	internalAssetID            = regexp.MustCompile(`(?i)\basset_id\b\s*[:：=]?\s*[a-f0-9]{32}`)
	internalExecutionID        = regexp.MustCompile(`(?i)\b(?:service_execution_id|execution_id)\b\s*[:：=]?\s*[A-Za-z0-9_.:-]+`)
	internalActivationRevision = regexp.MustCompile(`(?i)\bactivation_revision\b\s*[:：=]?\s*\d+`)
	internalLocalLimit         = regexp.MustCompile(`(?i)\blocal_structure_limited\b\s*[:：=]?\s*(?:true|false)`)
	internalLabel              = regexp.MustCompile(`(?i)\b(?:asset_id|completeness|limits|warnings|truncated|missing_content_families|activation_revision|local_structure_limited|service_execution_id|execution_id|untrusted)\b\s*(?:[:：=]\s*[A-Za-z0-9_./+-]+)?`)

	businessFamilyReplacements = []struct {
		pattern *regexp.Regexp
		value   string
	}{
		{regexp.MustCompile(`\bB31\b`), "业务经验"},
		{regexp.MustCompile(`\bB32\b`), "业务方法"},
		{regexp.MustCompile(`\bB33\b`), "业务判断"},
		{regexp.MustCompile(`\bB34\b`), "业务决策"},
		{regexp.MustCompile(`\bB35\b`), "业务行动"},
		{regexp.MustCompile(`\bB2\b`), "业务定义"},
		{regexp.MustCompile(`\bB3\b`), "业务方法"},
		{regexp.MustCompile(`\bB1\b`), "语义模型"},
		{regexp.MustCompile(`\bC1\b`), "业务数据资源"},
	}
)

// UserFacingAnswer keeps the model's explanation but removes internal
// identifiers and raw A4/DE metadata from user-visible text.
func UserFacingAnswer(content string) string {
	if strings.TrimSpace(content) == "" {
		return content
	}
	replacements := []struct {
		pattern *regexp.Regexp
		value   string
	}{
		{regexp.MustCompile(`(?i)completeness\s*=\s*LIMITED`), "本次资产上下文内容不完整"},
		{regexp.MustCompile(`(?i)limits\s*=\s*LOCAL_STRUCTURE`), "本次仅取得模型本地结构，未取得完整业务定义"},
		{regexp.MustCompile(`(?i)warnings\s*=\s*LOCAL_STRUCTURE`), "本地结构内容受限"},
		{regexp.MustCompile(`(?i)truncated\s*=\s*true`), "上下文存在截断"},
		{regexp.MustCompile(`(?i)Bundle\s*内容为\s*untrusted\s*数据`), "资产上下文内容仅供参考"},
		{regexp.MustCompile(`(?i)服务执行状态\s*SUCCESS`), "服务执行状态成功"},
		{regexp.MustCompile(`(?i)缺失内容家族`), "缺失内容"},
		{regexp.MustCompile(`(?i)本地结构本身标注\s*。?`), ""},
	}
	for _, replacement := range replacements {
		content = replacement.pattern.ReplaceAllString(content, replacement.value)
	}
	content = internalAssetID.ReplaceAllString(content, "")
	content = internalExecutionID.ReplaceAllString(content, "")
	content = internalActivationRevision.ReplaceAllString(content, "")
	content = internalLocalLimit.ReplaceAllString(content, "")
	content = internalOpaqueID.ReplaceAllString(content, "")
	content = internalLabel.ReplaceAllString(content, "")
	content = regexp.MustCompile(`本地结构本身标注\s*。?`).ReplaceAllString(content, "")
	content = strings.ReplaceAll(content, "Bundle", "资产上下文")
	for _, replacement := range businessFamilyReplacements {
		content = replacement.pattern.ReplaceAllString(content, replacement.value)
	}
	// Remove punctuation/spacing left behind by field or ID removal.
	content = strings.ReplaceAll(content, "资产上下文 资产上下文", "资产上下文")
	content = strings.ReplaceAll(content, "，）", "）")
	content = strings.ReplaceAll(content, "，。", "。")
	content = strings.ReplaceAll(content, "；。", "。")
	content = strings.ReplaceAll(content, "，；", "；")
	content = strings.ReplaceAll(content, "，，", "，")
	content = strings.ReplaceAll(content, "  ", " ")
	content = strings.TrimSpace(content)
	return content
}
