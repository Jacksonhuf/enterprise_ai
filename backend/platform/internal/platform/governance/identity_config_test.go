package governance

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"testing"
	"time"
)

func TestDelegationDoesNotIssueOrAcceptEmptySigningKey(t *testing.T) {
	p, _ := DemoIdentity("demo-user")
	p.Expires = time.Now().Add(time.Minute).Unix()
	// Construct the formerly accepted empty-key HMAC independently of Sign.
	body, _ := json.Marshal(p)
	payload := base64.RawURLEncoding.EncodeToString(body)
	mac := hmac.New(sha256.New, nil)
	mac.Write([]byte(payload))
	forged := payload + "." + base64.RawURLEncoding.EncodeToString(mac.Sum(nil))
	for _, key := range [][]byte{nil, {}} {
		if token := Sign(p, key); token != "" {
			t.Fatal("issued delegation without signing configuration")
		}
		if _, err := Verify(forged, key); err == nil {
			t.Fatal("accepted known empty-key signature")
		}
		if _, err := Verify(Sign(p, []byte("configured-key")), key); err == nil {
			t.Fatal("accepted token with unconfigured verifier")
		}
	}
	if _, err := Verify(forged, []byte("configured-key")); err == nil {
		t.Fatal("empty-key signature accepted by configured verifier")
	}
}
