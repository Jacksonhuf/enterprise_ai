package api

import (
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"fmt"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

const encryptedRecoveryRequestPrefix = "enc:v1:"

func recoveryRequestKey(signingKey []byte) [32]byte {
	material := append([]byte("cognara-recovery-request-v1\x00"), signingKey...)
	return sha256.Sum256(material)
}

func sealRecoveryRequest(signingKey []byte, request app.ToolCallReceipt) (json.RawMessage, error) {
	if len(request.RecoveryRequest) == 0 || !json.Valid(request.RecoveryRequest) {
		return nil, fmt.Errorf("recovery request is missing or invalid")
	}
	if len(signingKey) == 0 {
		return nil, fmt.Errorf("recovery request encryption key is unavailable")
	}
	key := recoveryRequestKey(signingKey)
	block, err := aes.NewCipher(key[:])
	if err != nil {
		return nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	nonce := make([]byte, gcm.NonceSize())
	if _, err := rand.Read(nonce); err != nil {
		return nil, err
	}
	aad := []byte(request.IdempotencyKey + "\x00" + request.RequestDigest)
	sealed := gcm.Seal(nonce, nonce, request.RecoveryRequest, aad)
	encoded := encryptedRecoveryRequestPrefix + base64.RawStdEncoding.EncodeToString(sealed)
	return json.Marshal(encoded)
}

func openRecoveryRequest(signingKey []byte, call app.ToolCallReceipt) (json.RawMessage, error) {
	if len(call.RecoveryRequest) == 0 || !json.Valid(call.RecoveryRequest) {
		return nil, fmt.Errorf("recovery request is missing or invalid")
	}
	var encoded string
	if json.Unmarshal(call.RecoveryRequest, &encoded) != nil ||
		len(encoded) <= len(encryptedRecoveryRequestPrefix) ||
		encoded[:len(encryptedRecoveryRequestPrefix)] != encryptedRecoveryRequestPrefix {
		// Legacy rows stored a plain JSON object. Keep them readable until the
		// next receipt update rewrites them in encrypted form.
		return append(json.RawMessage(nil), call.RecoveryRequest...), nil
	}
	sealed, err := base64.RawStdEncoding.DecodeString(encoded[len(encryptedRecoveryRequestPrefix):])
	if err != nil {
		return nil, fmt.Errorf("decode recovery request: %w", err)
	}
	key := recoveryRequestKey(signingKey)
	block, err := aes.NewCipher(key[:])
	if err != nil {
		return nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	if len(signingKey) == 0 || len(sealed) < gcm.NonceSize()+gcm.Overhead() {
		return nil, fmt.Errorf("recovery request authentication failed")
	}
	nonce := sealed[:gcm.NonceSize()]
	ciphertext := sealed[gcm.NonceSize():]
	aad := []byte(call.IdempotencyKey + "\x00" + call.RequestDigest)
	plain, err := gcm.Open(nil, nonce, ciphertext, aad)
	if err != nil || !json.Valid(plain) {
		return nil, fmt.Errorf("recovery request authentication failed")
	}
	return json.RawMessage(plain), nil
}

func encryptedRecoveryRequestsEqual(signingKey []byte, left, right app.ToolCallReceipt) bool {
	a, err := openRecoveryRequest(signingKey, left)
	if err != nil {
		return false
	}
	b, err := openRecoveryRequest(signingKey, right)
	return err == nil && bytes.Equal(a, b)
}
