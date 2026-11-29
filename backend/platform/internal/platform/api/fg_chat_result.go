package api

import (
	"encoding/json"
	"fmt"
	"strings"
)

type chatServiceProjection struct {
	Content     string
	ExecutionID string
}

type chatServiceResponse struct {
	Status string `json:"status"`
	Result *struct {
		Summary string `json:"summary"`
	} `json:"result"`
	Steps []struct {
		ExecutionID string `json:"execution_id"`
	} `json:"step_executions"`
	PartialReason string `json:"partial_reason"`
}

func projectChatServiceResult(raw []byte) (chatServiceProjection, error) {
	var response chatServiceResponse
	if err := json.Unmarshal(raw, &response); err != nil {
		return chatServiceProjection{}, err
	}
	summary := ""
	if response.Result != nil {
		summary = strings.TrimSpace(response.Result.Summary)
	}
	var content string
	switch response.Status {
	case "SUCCESS":
		if summary == "" {
			return chatServiceProjection{}, fmt.Errorf("successful service result has no summary")
		}
		content = summary
	case "EMPTY":
		content = "本次查询未返回满足条件的数据。"
	case "PARTIAL":
		reason := strings.TrimSpace(response.PartialReason)
		if reason == "" {
			return chatServiceProjection{}, fmt.Errorf("partial service result has no reason")
		}
		if summary == "" {
			content = "服务已完成部分计算，但结果不完整。"
		} else {
			content = summary
		}
		content += "\n\n结果不完整：" + reason + "。"
	default:
		return chatServiceProjection{}, fmt.Errorf("service result status %q is not displayable", response.Status)
	}
	content += "\n\n数据时点：2026-04-02。以上为合成验证数据；未纳入替代料和后续到货，不构成交期承诺。"
	executionID := ""
	if len(response.Steps) > 0 {
		executionID = response.Steps[0].ExecutionID
	}
	return chatServiceProjection{Content: content, ExecutionID: executionID}, nil
}
