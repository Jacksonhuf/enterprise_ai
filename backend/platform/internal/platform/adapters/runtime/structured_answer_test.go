package runtime

import (
	"encoding/json"
	"testing"
)

func TestParseModelAnswer(t *testing.T) {
	const markdown = "说明\n\n| 备选方案 | 成本 |\n|---|---|\n| A | 低 |"
	const response = `{"version":1,"kind":"business","markdown":"说明\n\n| 备选方案 | 成本 |\n|---|---|\n| A | 低 |","include_tool_table":true}`
	table := json.RawMessage(`{"status":"SUCCESS","result":{"type":"TABLE","columns":[{"name":"物料"}],"rows":[["芯片"]]}}`)
	for _, tc := range []struct {
		name         string
		result       json.RawMessage
		includeTable bool
	}{
		{name: "verified table", result: table, includeTable: true},
		{name: "missing result"},
		{name: "partial result", result: json.RawMessage(`{"status":"PARTIAL","result":{"type":"TABLE","columns":[{}],"rows":[[1]]}}`)},
	} {
		t.Run(tc.name, func(t *testing.T) {
			text, answer := ParseModelAnswer(response, tc.result)
			if text != markdown || answer == nil || answer.Kind != "business" || answer.IncludeToolTable != tc.includeTable {
				t.Fatalf("unexpected rendered answer: %q %+v", text, answer)
			}
		})
	}
	if text, answer := ParseModelAnswer(markdown, table); text != markdown || answer != nil {
		t.Fatalf("legacy Markdown must survive: %q %+v", text, answer)
	}
	if text, answer := ParseModelAnswer(`{"version":1,"kind":"conversation","markdown":"术语解释"}`, nil); text != "术语解释" || answer == nil || answer.IncludeToolTable {
		t.Fatalf("conversation without a table reference must render as prose: %q %+v", text, answer)
	}
	raw := "{\"version\":1,\"kind\":\"conversation\",\"markdown\":\"目标数量须为正整数。\n\n- 请修正负数\",\"include_tool_table\":false}"
	if text, answer := ParseModelAnswer(raw, nil); text != "目标数量须为正整数。\n\n- 请修正负数" || answer == nil {
		t.Fatalf("model's literal line breaks were not preserved: %q %+v", text, answer)
	}
}
