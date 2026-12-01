package governance

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"strconv"
	"strings"
	"time"
)

type Principal struct {
	TenantID      string   `json:"tenant_id"`
	UserID        string   `json:"actor_user_id"`
	Name          string   `json:"name"`
	Role          string   `json:"role"`
	Scope         string   `json:"scope"`
	Groups        []string `json:"groups,omitempty"`
	ApplicationID string   `json:"application_id,omitempty"`
	ReleaseID     string   `json:"application_release_id,omitempty"`
	TurnID        string   `json:"turn_id,omitempty"`
	Audience      string   `json:"audience"`
	Purpose       string   `json:"purpose"`
	TokenID       string   `json:"-"`
	IssuedAt      int64    `json:"iat,omitempty"`
	Expires       int64    `json:"expires"`
}

// HasGroup reports whether groupID is present in groups.
func HasGroup(groups []string, groupID string) bool {
	if strings.TrimSpace(groupID) == "" {
		return false
	}
	for _, g := range groups {
		if g == groupID {
			return true
		}
	}
	return false
}

// ValidCanonicalTenantID enforces the R09 principal contract: 1..20 ASCII decimal
// digits, non-zero, no leading zeros, and within uint64 range.
func ValidCanonicalTenantID(id string) bool {
	if len(id) == 0 || len(id) > 20 || id[0] < '1' || id[0] > '9' {
		return false
	}
	for i := 1; i < len(id); i++ {
		if id[i] < '0' || id[i] > '9' {
			return false
		}
	}
	v, err := strconv.ParseUint(id, 10, 64)
	return err == nil && v > 0
}

func DemoIdentity(token string) (Principal, error) {
	p := Principal{TenantID: "42", Scope: "east", Audience: "cognitive-business"}
	switch token {
	case "demo-user":
		p.UserID = token
		p.Name = "张敏"
		p.Role = "user"
		p.Groups = []string{"all-users"}
	case "demo-engineer":
		p.UserID = token
		p.Name = "应用开发者"
		p.Role = "engineer"
		p.Groups = []string{"all-users"}
	case "demo-admin":
		p.UserID = token
		p.Name = "企业与平台管理员"
		p.Role = "admin"
		p.Groups = []string{"all-users"}
	case "demo-outsider":
		p.UserID = token
		p.Name = "隔离验证账户"
		p.Role = "user"
		p.TenantID = "43"
		p.Scope = "west"
	default:
		return p, errors.New("invalid demo credential")
	}
	return p, nil
}
func (p Principal) CanBuild() bool { return p.Role == "engineer" || p.Role == "admin" }
func Sign(p Principal, key []byte) string {
	if len(key) == 0 {
		return "" // No delegation can be issued without configured signing material.
	}
	now := time.Now()
	p.IssuedAt = now.Unix()
	p.Expires = now.Add(5 * time.Minute).Unix()
	b, _ := json.Marshal(p)
	v := base64.RawURLEncoding.EncodeToString(b)
	m := hmac.New(sha256.New, key)
	m.Write([]byte(v))
	return v + "." + base64.RawURLEncoding.EncodeToString(m.Sum(nil))
}
func Verify(token string, key []byte) (Principal, error) {
	return VerifyWithKeys(token, key)
}

// VerifyWithKeys validates a delegation token against an ordered key ring
// (active key followed by previous rotation keys). Empty keys are ignored; if
// no non-empty key is provided, verification fails closed.
func VerifyWithKeys(token string, keys ...[]byte) (Principal, error) {
	var p Principal
	usable := make([][]byte, 0, len(keys))
	for _, k := range keys {
		if len(k) > 0 {
			usable = append(usable, k)
		}
	}
	if len(usable) == 0 {
		return p, errors.New("delegation authentication unavailable")
	}
	a := strings.Split(token, ".")
	if len(a) != 2 {
		return p, errors.New("invalid delegation")
	}
	sig, e := base64.RawURLEncoding.DecodeString(a[1])
	if e != nil {
		return p, e
	}
	matched := false
	for _, key := range usable {
		m := hmac.New(sha256.New, key)
		m.Write([]byte(a[0]))
		if hmac.Equal(sig, m.Sum(nil)) {
			matched = true
			break
		}
	}
	if !matched {
		return p, errors.New("invalid delegation")
	}
	b, e := base64.RawURLEncoding.DecodeString(a[0])
	if e != nil {
		return p, e
	}
	if e = json.Unmarshal(b, &p); e != nil {
		return p, e
	}
	if p.Expires <= time.Now().Unix() || p.Audience != "cognitive-business" {
		return p, errors.New("expired or wrong audience")
	}
	return p, nil
}
