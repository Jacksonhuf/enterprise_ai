package runtime

import (
	"encoding/json"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

const answerFormatPrompt = `
最终回复输出一个 JSON 对象，不加代码围栏：{"version":1,"kind":"conversation","markdown":"面向用户的回答","include_tool_table":false}。
kind 使用 conversation 表示普通对话、澄清、术语解释、举例，或说明已有结果的数据时点、查询内容、业务逻辑和计算过程。可直接依据历史回复及其中的 historical_tool_result 解释，示例数据请注明为示例。只有提供本轮新增的业务查询、计算或执行结论时，才使用 business。不得声明未核实的业务事实、数值或执行结论。
若你希望在回复正文后直接展示本轮最后一个成功的服务表格，将 include_tool_table 设为 true，并在 markdown 中解释该表的意义和适用范围。可点出关键发现，避免把同一组明细重新写成表格或逐行列表。其他分析和对比可正常写入 markdown。没有这样的表格、或它只是执行依据时，设为 false。工具调用仍使用工具各自的参数结构。`

func modelAnswerHistory(message app.Message) string {
	var result json.RawMessage
	if json.Valid(message.Result) {
		result = message.Result
	}
	encoded, _ := json.Marshal(struct {
		Version          int             `json:"version"`
		Kind             string          `json:"kind"`
		Markdown         string          `json:"markdown"`
		IncludeToolTable bool            `json:"include_tool_table"`
		ToolResult       json.RawMessage `json:"historical_tool_result,omitempty"`
	}{1, message.Answer.Kind, message.Content, message.Answer.IncludeToolTable, result})
	return string(encoded)
}

// ParseModelAnswer validates the answer envelope and resolves any table request
// against the current turn's service result. Older providers can return Markdown.
func ParseModelAnswer(raw string, serviceResult json.RawMessage) (string, *app.AnswerPresentation) {
	var answer struct {
		Version          int    `json:"version"`
		Kind             string `json:"kind"`
		Markdown         string `json:"markdown"`
		IncludeToolTable bool   `json:"include_tool_table"`
	}
	encoded := strings.TrimSpace(raw)
	if body, ok := strings.CutPrefix(encoded, "```json\n"); ok {
		if body, ok := strings.CutSuffix(body, "\n```"); ok {
			encoded = body
		}
	}
	if json.Unmarshal(escapeAnswerControls(encoded), &answer) != nil || answer.Version != 1 ||
		(answer.Kind != "conversation" && answer.Kind != "business") {
		return raw, nil
	}
	content := answer.Markdown
	if strings.TrimSpace(content) == "" {
		return raw, nil
	}
	var service struct {
		Status string `json:"status"`
		Result struct {
			Type    string              `json:"type"`
			Columns []json.RawMessage   `json:"columns"`
			Rows    [][]json.RawMessage `json:"rows"`
		} `json:"result"`
	}
	includeTable := answer.IncludeToolTable && json.Unmarshal(serviceResult, &service) == nil &&
		service.Status == "SUCCESS" && strings.EqualFold(service.Result.Type, "TABLE") &&
		len(service.Result.Columns) > 0 && len(service.Result.Rows) > 0
	return content, &app.AnswerPresentation{Kind: answer.Kind, IncludeToolTable: includeTable}
}

// Some providers emit literal line breaks inside JSON strings. Escape those
// control bytes before decoding so the Markdown value retains its exact text.
func escapeAnswerControls(encoded string) []byte {
	data := []byte(encoded)
	if !strings.HasPrefix(encoded, "{") || json.Valid(data) {
		return data
	}
	var normalized strings.Builder
	quoted, escaped := false, false
	for _, c := range data {
		switch {
		case escaped:
			escaped = false
		case quoted && c == '\\':
			escaped = true
		case c == '"':
			quoted = !quoted
		case quoted && c < 0x20:
			const hex = "0123456789abcdef"
			normalized.WriteString(`\u00`)
			normalized.WriteByte(hex[c>>4])
			normalized.WriteByte(hex[c&15])
			continue
		}
		normalized.WriteByte(c)
	}
	return []byte(normalized.String())
}
