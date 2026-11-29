package api

import "encoding/json"

type remoteCancelResponse struct {
	Status string `json:"status"`
}

func projectRemoteCancelStatus(raw []byte) string {
	var response remoteCancelResponse
	if json.Unmarshal(raw, &response) == nil {
		switch response.Status {
		case "ACCEPTED", "CANCELED", "ALREADY_TERMINAL", "NOT_SUPPORTED":
			return response.Status
		}
	}
	return "UNKNOWN"
}
