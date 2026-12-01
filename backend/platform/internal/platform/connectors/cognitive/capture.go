package cognitive

import (
	"encoding/json"
	"os"
	"strings"
	"sync"
)

var captureMu sync.Mutex

func recordContractCapture(provider, method, path string, request any, status int, response any) {
	provider = strings.TrimSpace(provider)
	capturePath := os.Getenv("COGNARA_CONTRACT_CAPTURE")
	if provider == "" || capturePath == "" || !strings.HasPrefix(path, "/internal/") {
		return
	}
	record := map[string]any{
		"method":   method,
		"path":     path,
		"request":  request,
		"status":   status,
		"response": response,
		"provider": provider,
	}
	b, err := json.Marshal(record)
	if err != nil {
		return
	}
	captureMu.Lock()
	defer captureMu.Unlock()
	f, err := os.OpenFile(capturePath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
	if err != nil {
		return
	}
	_, _ = f.Write(append(b, '\n'))
	_ = f.Close()
}

func decodeJSONBody(b []byte) any {
	if len(b) == 0 {
		return nil
	}
	if !json.Valid(b) {
		return map[string]any{"_raw": string(b)}
	}
	var out any
	_ = json.Unmarshal(b, &out)
	return out
}