package api

import (
	"bytes"
	"encoding/json"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func TestRecoveryRequestIsEncryptedAndRoundTrips(t *testing.T) {
	key := []byte("0123456789abcdef0123456789abcdef")
	plain := json.RawMessage(`{"arguments":{"order_id":"SO1002","target_quantity":350}}`)
	call := app.ToolCallReceipt{
		ID: "call-1", IdempotencyKey: "call-1",
		RequestDigest:   "sha256:" + string(bytes.Repeat([]byte("a"), 64)),
		RecoveryRequest: plain,
	}
	sealed, err := sealRecoveryRequest(key, call)
	if err != nil {
		t.Fatal(err)
	}
	if bytes.Contains(sealed, []byte("target_quantity")) || bytes.Contains(sealed, key) {
		t.Fatal("sealed recovery request exposed plaintext or key material")
	}
	call.RecoveryRequest = sealed
	opened, err := openRecoveryRequest(key, call)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(opened, plain) {
		t.Fatalf("opened recovery request=%s", opened)
	}
	again, err := sealRecoveryRequest(key, app.ToolCallReceipt{
		ID: "call-1", IdempotencyKey: "call-1", RequestDigest: call.RequestDigest,
		RecoveryRequest: plain,
	})
	if err != nil || bytes.Equal(sealed, again) {
		t.Fatal("recovery request encryption did not use a fresh nonce")
	}
	var encoded string
	if err := json.Unmarshal(sealed, &encoded); err != nil {
		t.Fatal(err)
	}
	index := len(encoded) / 2
	replacement := byte('A')
	if encoded[index] == replacement {
		replacement = 'B'
	}
	encoded = encoded[:index] + string(replacement) + encoded[index+1:]
	call.RecoveryRequest, _ = json.Marshal(encoded)
	if _, err := openRecoveryRequest(key, call); err == nil {
		t.Fatal("tampered recovery request was accepted")
	}
}

func TestLegacyPlainRecoveryRequestRemainsReadable(t *testing.T) {
	call := app.ToolCallReceipt{
		IdempotencyKey:  "legacy-call",
		RequestDigest:   "sha256:" + string(bytes.Repeat([]byte("b"), 64)),
		RecoveryRequest: json.RawMessage(`{"arguments":{"order_id":"SO1002"}}`),
	}
	opened, err := openRecoveryRequest([]byte("0123456789abcdef"), call)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(opened, call.RecoveryRequest) {
		t.Fatalf("legacy recovery request changed: %s", opened)
	}
}
