package governance

import (
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rsa"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"
	"unicode"

	"github.com/golang-jwt/jwt/v5"
)

const (
	defaultJWTClockSkew   = 30 * time.Second
	maxJWTClockSkew       = 5 * time.Minute
	defaultJWKSCacheTTL   = 5 * time.Minute
	defaultJWKSRefreshMin = 2 * time.Second
	maxJWKSResponseBytes  = 1 << 20 // 1 MiB
	maxSubjectLength      = 128
)

// RevocationCheckInput describes a verified browser JWT or service delegation
// being checked against an active revocation authority.
type RevocationCheckInput struct {
	TokenID  string
	TenantID string
	UserID   string
	IssuedAt time.Time
}

// RevocationChecker decides whether a verified token or principal has been
// revoked. Any non-nil error MUST be treated as fail-closed by callers.
type RevocationChecker interface {
	IsRevoked(ctx context.Context, in RevocationCheckInput) (bool, error)
}

// TokenRevoker is implemented by revocation stores that support active token
// and subject-cutoff revocation (for example on explicit user logout).
type TokenRevoker interface {
	RevokeToken(jti string, expiresAt time.Time)
	RevokeSubjectBefore(tenantID, userID string, cutoff time.Time)
}

// RevocationCheckerFunc adapts a function to RevocationChecker.
type RevocationCheckerFunc func(ctx context.Context, in RevocationCheckInput) (bool, error)

func (f RevocationCheckerFunc) IsRevoked(ctx context.Context, in RevocationCheckInput) (bool, error) {
	return f(ctx, in)
}

// RevocationList is a thread-safe in-memory revocation store supporting both
// per-token (jti) revocation and subject-wide cutoff revocation (e.g. logout
// or compromised session invalidation).
type RevocationList struct {
	mu             sync.RWMutex
	tokens         map[string]time.Time // jti -> expiry (zero means permanent)
	subjectCutoffs map[string]time.Time // tenantID\x00userID -> revoke tokens issued at or before cutoff
	now            func() time.Time
}

func NewRevocationList() *RevocationList {
	return &RevocationList{
		tokens:         map[string]time.Time{},
		subjectCutoffs: map[string]time.Time{},
		now:            time.Now,
	}
}

func subjectRevocationKey(tenantID, userID string) string {
	return tenantID + "\x00" + userID
}

// RevokeToken revokes a specific JWT ID until expiresAt (or permanently when expiresAt is zero).
func (r *RevocationList) RevokeToken(jti string, expiresAt time.Time) {
	if strings.TrimSpace(jti) == "" {
		return
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.tokens == nil {
		r.tokens = map[string]time.Time{}
	}
	r.tokens[jti] = expiresAt
}

// RevokeSubjectBefore revokes all tokens/delegations for (tenantID, userID)
// whose IssuedAt is zero or <= cutoff.
func (r *RevocationList) RevokeSubjectBefore(tenantID, userID string, cutoff time.Time) {
	if strings.TrimSpace(tenantID) == "" || strings.TrimSpace(userID) == "" {
		return
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.subjectCutoffs == nil {
		r.subjectCutoffs = map[string]time.Time{}
	}
	key := subjectRevocationKey(tenantID, userID)
	if existing, ok := r.subjectCutoffs[key]; !ok || cutoff.After(existing) {
		r.subjectCutoffs[key] = cutoff
	}
}

// PruneExpired drops expired jti entries. Subject cutoffs are retained.
func (r *RevocationList) PruneExpired() {
	now := time.Now()
	if r.now != nil {
		now = r.now()
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	for jti, exp := range r.tokens {
		if !exp.IsZero() && !exp.After(now) {
			delete(r.tokens, jti)
		}
	}
}

func (r *RevocationList) IsRevoked(_ context.Context, in RevocationCheckInput) (bool, error) {
	if r == nil {
		return false, nil
	}
	now := time.Now()
	if r.now != nil {
		now = r.now()
	}
	r.mu.RLock()
	defer r.mu.RUnlock()
	if in.TokenID != "" {
		if exp, ok := r.tokens[in.TokenID]; ok {
			if exp.IsZero() || exp.After(now) {
				return true, nil
			}
		}
	}
	if in.TenantID != "" && in.UserID != "" {
		if cutoff, ok := r.subjectCutoffs[subjectRevocationKey(in.TenantID, in.UserID)]; ok {
			// Tokens without iat or issued at/before the cutoff fail closed.
			if in.IssuedAt.IsZero() || !in.IssuedAt.After(cutoff) {
				return true, nil
			}
		}
	}
	return false, nil
}

// KeySet resolves verification keys by JWT header "kid".
type KeySet interface {
	LookupKey(ctx context.Context, kid string) (any, error)
}

// StaticKeyRing holds an in-memory set of verification keys keyed by kid and
// supports concurrent key rotation and retirement.
type StaticKeyRing struct {
	mu   sync.RWMutex
	keys map[string]any
}

func NewStaticKeyRing(initial map[string]any) *StaticKeyRing {
	ring := &StaticKeyRing{keys: map[string]any{}}
	for kid, key := range initial {
		if strings.TrimSpace(kid) != "" && key != nil {
			ring.keys[kid] = key
		}
	}
	return ring
}

func (r *StaticKeyRing) Set(kid string, key any) {
	if strings.TrimSpace(kid) == "" || key == nil {
		return
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.keys == nil {
		r.keys = map[string]any{}
	}
	r.keys[kid] = key
}

func (r *StaticKeyRing) Remove(kid string) {
	r.mu.Lock()
	defer r.mu.Unlock()
	delete(r.keys, kid)
}

func (r *StaticKeyRing) LookupKey(_ context.Context, kid string) (any, error) {
	if strings.TrimSpace(kid) == "" {
		return nil, errors.New("missing jwt key id")
	}
	r.mu.RLock()
	defer r.mu.RUnlock()
	key, ok := r.keys[kid]
	if !ok || key == nil {
		return nil, fmt.Errorf("unknown jwt key id %q", kid)
	}
	return key, nil
}

// JWKSConfig configures an HTTP(S) JWKS key set with bounded caching and
// automatic refresh-on-miss for zero-downtime key rotation.
type JWKSConfig struct {
	URL                string
	Client             *http.Client
	CacheTTL           time.Duration
	MinRefreshInterval time.Duration
	AllowInsecureHTTP  bool
	Now                func() time.Time
}

// JWKSKeySet fetches and caches RFC 7517 JSON Web Key Sets for RS256/384/512
// and ES256/384/512 signature verification.
type JWKSKeySet struct {
	endpoint           string
	client             *http.Client
	cacheTTL           time.Duration
	minRefreshInterval time.Duration
	now                func() time.Time

	mu          sync.Mutex
	keys        map[string]any
	fetchedAt   time.Time
	lastAttempt time.Time
}

func NewJWKSKeySet(cfg JWKSConfig) (*JWKSKeySet, error) {
	raw := strings.TrimSpace(cfg.URL)
	if raw == "" {
		return nil, errors.New("jwks url is required")
	}
	parsed, err := url.Parse(raw)
	if err != nil || parsed.Host == "" {
		return nil, errors.New("invalid jwks url")
	}
	scheme := strings.ToLower(parsed.Scheme)
	if scheme != "https" {
		if scheme != "http" || !cfg.AllowInsecureHTTP {
			return nil, errors.New("jwks url must use https")
		}
	}
	ttl := cfg.CacheTTL
	if ttl <= 0 {
		ttl = defaultJWKSCacheTTL
	}
	minRefresh := cfg.MinRefreshInterval
	if minRefresh < 0 {
		minRefresh = 0
	} else if minRefresh == 0 && cfg.CacheTTL == 0 {
		minRefresh = defaultJWKSRefreshMin
	}
	client := cfg.Client
	if client == nil {
		client = &http.Client{Timeout: 5 * time.Second}
	}
	nowFn := cfg.Now
	if nowFn == nil {
		nowFn = time.Now
	}
	return &JWKSKeySet{
		endpoint:           raw,
		client:             client,
		cacheTTL:           ttl,
		minRefreshInterval: minRefresh,
		now:                nowFn,
		keys:               map[string]any{},
	}, nil
}

func (j *JWKSKeySet) LookupKey(ctx context.Context, kid string) (any, error) {
	if strings.TrimSpace(kid) == "" {
		return nil, errors.New("missing jwt key id")
	}
	j.mu.Lock()
	defer j.mu.Unlock()

	now := j.now()
	expired := j.fetchedAt.IsZero() || now.Sub(j.fetchedAt) >= j.cacheTTL
	if !expired {
		if key, ok := j.keys[kid]; ok {
			return key, nil
		}
		// Unknown kid while cache is still fresh: allow a rate-limited refresh
		// so newly rotated IdP signing keys take effect without restart.
		if !j.lastAttempt.IsZero() && now.Sub(j.lastAttempt) < j.minRefreshInterval {
			return nil, fmt.Errorf("unknown jwt key id %q", kid)
		}
	}
	if err := j.refreshLocked(ctx, now); err != nil {
		return nil, err
	}
	key, ok := j.keys[kid]
	if !ok {
		return nil, fmt.Errorf("unknown jwt key id %q", kid)
	}
	return key, nil
}

func (j *JWKSKeySet) refreshLocked(ctx context.Context, now time.Time) error {
	j.lastAttempt = now
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, j.endpoint, nil)
	if err != nil {
		return err
	}
	req.Header.Set("Accept", "application/json")
	resp, err := j.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("jwks endpoint returned HTTP %d", resp.StatusCode)
	}
	body, err := io.ReadAll(io.LimitReader(resp.Body, maxJWKSResponseBytes+1))
	if err != nil {
		return err
	}
	if len(body) > maxJWKSResponseBytes {
		return errors.New("jwks response exceeds size limit")
	}
	var payload struct {
		Keys []jwkEntry `json:"keys"`
	}
	if err := json.Unmarshal(body, &payload); err != nil {
		return err
	}
	parsed := map[string]any{}
	for _, entry := range payload.Keys {
		if entry.Kid == "" {
			continue
		}
		if entry.Use != "" && entry.Use != "sig" {
			continue
		}
		key, err := entry.toPublicKey()
		if err != nil {
			continue
		}
		parsed[entry.Kid] = key
	}
	if len(parsed) == 0 {
		return errors.New("jwks contains no usable signing keys")
	}
	j.keys = parsed
	j.fetchedAt = now
	return nil
}

type jwkEntry struct {
	Kty string `json:"kty"`
	Use string `json:"use"`
	Kid string `json:"kid"`
	Alg string `json:"alg"`
	N   string `json:"n"`
	E   string `json:"e"`
	Crv string `json:"crv"`
	X   string `json:"x"`
	Y   string `json:"y"`
}

func (e jwkEntry) toPublicKey() (any, error) {
	switch e.Kty {
	case "RSA":
		nBytes, err := base64.RawURLEncoding.DecodeString(e.N)
		if err != nil || len(nBytes) == 0 {
			return nil, errors.New("invalid rsa modulus")
		}
		eBytes, err := base64.RawURLEncoding.DecodeString(e.E)
		if err != nil || len(eBytes) == 0 || len(eBytes) > 8 {
			return nil, errors.New("invalid rsa exponent")
		}
		exp := new(big.Int).SetBytes(eBytes)
		if !exp.IsInt64() || exp.Int64() < 3 {
			return nil, errors.New("invalid rsa exponent value")
		}
		pub := &rsa.PublicKey{
			N: new(big.Int).SetBytes(nBytes),
			E: int(exp.Int64()),
		}
		if pub.N.BitLen() < 2048 {
			return nil, errors.New("rsa key size below 2048 bits")
		}
		return pub, nil
	case "EC":
		var curve elliptic.Curve
		switch e.Crv {
		case "P-256":
			curve = elliptic.P256()
		case "P-384":
			curve = elliptic.P384()
		case "P-521":
			curve = elliptic.P521()
		default:
			return nil, errors.New("unsupported ec curve")
		}
		xBytes, err := base64.RawURLEncoding.DecodeString(e.X)
		if err != nil || len(xBytes) == 0 {
			return nil, errors.New("invalid ec x coordinate")
		}
		yBytes, err := base64.RawURLEncoding.DecodeString(e.Y)
		if err != nil || len(yBytes) == 0 {
			return nil, errors.New("invalid ec y coordinate")
		}
		x := new(big.Int).SetBytes(xBytes)
		y := new(big.Int).SetBytes(yBytes)
		if !curve.IsOnCurve(x, y) {
			return nil, errors.New("ec point not on curve")
		}
		return &ecdsa.PublicKey{Curve: curve, X: x, Y: y}, nil
	default:
		return nil, errors.New("unsupported jwk key type")
	}
}

// JWTConfig configures the shared production SSO/JWT browser identity port.
// Missing required configuration (Issuer, Audience, KeySet) fails closed.
type JWTConfig struct {
	Issuer            string
	Audience          string
	AllowedAlgorithms []string
	KeySet            KeySet
	TenantClaim       string
	RoleClaim         string
	RolesClaim        string
	GroupsClaim       string
	ScopeClaim        string
	NameClaim         string
	RoleMapping       map[string]string
	AllowedTenants    []string
	ClockSkew         time.Duration
	RequireJTI        bool
	Revocation        RevocationChecker
	Directory         IdentityDirectory
	Now               func() time.Time
}

var supportedJWTAlgs = map[string]string{
	"RS256": "rsa",
	"RS384": "rsa",
	"RS512": "rsa",
	"ES256": "ec",
	"ES384": "ec",
	"ES512": "ec",
	"HS256": "hmac",
	"HS384": "hmac",
	"HS512": "hmac",
}

func isValidFGRole(role string) bool {
	return role == "user" || role == "engineer" || role == "admin"
}

func roleRank(role string) int {
	switch role {
	case "admin":
		return 3
	case "engineer":
		return 2
	case "user":
		return 1
	default:
		return 0
	}
}

func validSubject(sub string) bool {
	if len(sub) == 0 || len(sub) > maxSubjectLength || strings.TrimSpace(sub) != sub {
		return false
	}
	for _, r := range sub {
		if unicode.IsControl(r) {
			return false
		}
	}
	return true
}

// NewJWTIdentityResolver constructs a fail-closed browser identity resolver
// suitable for api.Server.ResolveBrowserIdentity.
func NewJWTIdentityResolver(cfg JWTConfig) (func(*http.Request) (Principal, error), error) {
	issuer := strings.TrimSpace(cfg.Issuer)
	audience := strings.TrimSpace(cfg.Audience)
	if issuer == "" || audience == "" || cfg.KeySet == nil {
		return nil, errors.New("jwt identity requires issuer, audience, and key set")
	}

	algs := cfg.AllowedAlgorithms
	if len(algs) == 0 {
		algs = []string{"RS256", "ES256"}
	}
	validatedAlgs := make([]string, 0, len(algs))
	seenAlgs := map[string]bool{}
	for _, alg := range algs {
		alg = strings.TrimSpace(alg)
		if _, ok := supportedJWTAlgs[alg]; !ok {
			return nil, fmt.Errorf("unsupported jwt algorithm %q", alg)
		}
		if !seenAlgs[alg] {
			seenAlgs[alg] = true
			validatedAlgs = append(validatedAlgs, alg)
		}
	}

	tenantClaim := strings.TrimSpace(cfg.TenantClaim)
	if tenantClaim == "" {
		tenantClaim = "tenant_id"
	}
	roleClaim := strings.TrimSpace(cfg.RoleClaim)
	if roleClaim == "" {
		roleClaim = "role"
	}
	rolesClaim := strings.TrimSpace(cfg.RolesClaim)
	groupsClaim := strings.TrimSpace(cfg.GroupsClaim)
	if groupsClaim == "" {
		groupsClaim = "groups"
	}
	scopeClaim := strings.TrimSpace(cfg.ScopeClaim)
	if scopeClaim == "" {
		scopeClaim = "scope"
	}
	nameClaim := strings.TrimSpace(cfg.NameClaim)
	if nameClaim == "" {
		nameClaim = "name"
	}

	roleMapping := map[string]string{}
	if len(cfg.RoleMapping) == 0 {
		roleMapping["user"] = "user"
		roleMapping["engineer"] = "engineer"
		roleMapping["admin"] = "admin"
	} else {
		for external, target := range cfg.RoleMapping {
			ext := strings.TrimSpace(external)
			if ext == "" || !isValidFGRole(target) {
				return nil, fmt.Errorf("invalid role mapping %q -> %q", external, target)
			}
			roleMapping[ext] = target
		}
	}

	var allowedTenants map[string]bool
	if len(cfg.AllowedTenants) > 0 {
		allowedTenants = map[string]bool{}
		for _, t := range cfg.AllowedTenants {
			if !ValidCanonicalTenantID(t) {
				return nil, fmt.Errorf("invalid allowed tenant id %q", t)
			}
			allowedTenants[t] = true
		}
	}

	skew := cfg.ClockSkew
	if skew < 0 {
		return nil, errors.New("negative jwt clock skew")
	}
	if skew == 0 {
		skew = defaultJWTClockSkew
	}
	if skew > maxJWTClockSkew {
		return nil, errors.New("jwt clock skew exceeds maximum")
	}

	nowFn := cfg.Now
	if nowFn == nil {
		nowFn = time.Now
	}

	parser := jwt.NewParser(
		jwt.WithValidMethods(validatedAlgs),
		jwt.WithIssuer(issuer),
		jwt.WithAudience(audience),
		jwt.WithExpirationRequired(),
		jwt.WithLeeway(skew),
		jwt.WithTimeFunc(nowFn),
	)

	return func(r *http.Request) (Principal, error) {
		values := r.Header.Values("Authorization")
		if len(values) != 1 || !strings.HasPrefix(values[0], "Bearer ") {
			return Principal{}, errors.New("missing bearer token")
		}
		rawToken := strings.TrimSpace(strings.TrimPrefix(values[0], "Bearer "))
		if rawToken == "" || strings.ContainsAny(rawToken, " \t\r\n") {
			return Principal{}, errors.New("malformed bearer token")
		}

		claims := jwt.MapClaims{}
		parsed, err := parser.ParseWithClaims(rawToken, claims, func(tok *jwt.Token) (any, error) {
			alg, _ := tok.Header["alg"].(string)
			family, ok := supportedJWTAlgs[alg]
			if !ok {
				return nil, errors.New("disallowed jwt algorithm")
			}
			kid, _ := tok.Header["kid"].(string)
			if strings.TrimSpace(kid) == "" {
				return nil, errors.New("missing jwt kid header")
			}
			key, err := cfg.KeySet.LookupKey(r.Context(), kid)
			if err != nil {
				return nil, err
			}
			if !keyMatchesAlgorithmFamily(key, family) {
				return nil, errors.New("jwt key type does not match algorithm")
			}
			return key, nil
		})
		if err != nil || parsed == nil || !parsed.Valid {
			return Principal{}, errors.New("invalid jwt credential")
		}

		sub, err := claims.GetSubject()
		if err != nil || !validSubject(sub) {
			return Principal{}, errors.New("invalid jwt subject")
		}

		tenantID, ok := claims[tenantClaim].(string)
		if !ok || !ValidCanonicalTenantID(tenantID) {
			return Principal{}, errors.New("invalid jwt tenant claim")
		}
		if allowedTenants != nil && !allowedTenants[tenantID] {
			return Principal{}, errors.New("jwt tenant not allowed")
		}

		role, ok := resolveMappedRole(claims, roleClaim, rolesClaim, roleMapping)
		if !ok {
			return Principal{}, errors.New("jwt role not mapped")
		}

		scope, err := optionalStringClaim(claims, scopeClaim)
		if err != nil {
			return Principal{}, err
		}
		name, err := optionalStringClaim(claims, nameClaim)
		if err != nil {
			return Principal{}, err
		}
		jti, err := optionalStringClaim(claims, "jti")
		if err != nil {
			return Principal{}, err
		}
		if cfg.RequireJTI && strings.TrimSpace(jti) == "" {
			return Principal{}, errors.New("missing jwt jti claim")
		}

		groups, err := optionalStringSliceClaim(claims, groupsClaim)
		if err != nil {
			return Principal{}, err
		}

		var issuedAt time.Time
		if iat, err := claims.GetIssuedAt(); err == nil && iat != nil {
			issuedAt = iat.Time
		}
		var expiresAt int64
		if exp, err := claims.GetExpirationTime(); err == nil && exp != nil {
			expiresAt = exp.Time.Unix()
		}

		if cfg.Revocation != nil {
			revoked, err := cfg.Revocation.IsRevoked(r.Context(), RevocationCheckInput{
				TokenID:  jti,
				TenantID: tenantID,
				UserID:   sub,
				IssuedAt: issuedAt,
			})
			if err != nil || revoked {
				return Principal{}, errors.New("jwt credential revoked")
			}
		}

		if cfg.Directory != nil {
			dirUser, ok, err := cfg.Directory.GetUser(r.Context(), tenantID, sub)
			if err != nil {
				return Principal{}, errors.New("identity directory unavailable")
			}
			if !ok || dirUser.Status != DirectoryStatusActive {
				return Principal{}, errors.New("identity user inactive or not found")
			}
			groups = dedupeStrings(dirUser.Groups)
			if name == "" {
				name = dirUser.Name
			}
			if scope == "" {
				scope = dirUser.Scope
			}
		}

		return Principal{
			TenantID: tenantID,
			UserID:   sub,
			Name:     name,
			Role:     role,
			Scope:    scope,
			Groups:   groups,
			Audience: "cognitive-business",
			IssuedAt: issuedAt.Unix(),
			Expires:  expiresAt,
			TokenID:  jti,
		}, nil
	}, nil
}

func keyMatchesAlgorithmFamily(key any, family string) bool {
	switch family {
	case "rsa":
		_, ok := key.(*rsa.PublicKey)
		return ok
	case "ec":
		_, ok := key.(*ecdsa.PublicKey)
		return ok
	case "hmac":
		b, ok := key.([]byte)
		return ok && len(b) >= 32
	default:
		return false
	}
}

func optionalStringClaim(claims jwt.MapClaims, key string) (string, error) {
	raw, exists := claims[key]
	if !exists || raw == nil {
		return "", nil
	}
	s, ok := raw.(string)
	if !ok {
		return "", fmt.Errorf("jwt claim %q must be a string", key)
	}
	return strings.TrimSpace(s), nil
}

func optionalStringSliceClaim(claims jwt.MapClaims, key string) ([]string, error) {
	raw, exists := claims[key]
	if !exists || raw == nil {
		return nil, nil
	}
	var out []string
	switch items := raw.(type) {
	case []any:
		out = make([]string, 0, len(items))
		for _, item := range items {
			s, ok := item.(string)
			if !ok {
				return nil, fmt.Errorf("jwt claim %q must contain only strings", key)
			}
			trimmed := strings.TrimSpace(s)
			if trimmed == "" {
				continue
			}
			if !validSubject(trimmed) {
				return nil, fmt.Errorf("jwt claim %q contains invalid group id", key)
			}
			out = append(out, trimmed)
		}
	case []string:
		out = make([]string, 0, len(items))
		for _, item := range items {
			trimmed := strings.TrimSpace(item)
			if trimmed == "" {
				continue
			}
			if !validSubject(trimmed) {
				return nil, fmt.Errorf("jwt claim %q contains invalid group id", key)
			}
			out = append(out, trimmed)
		}
	default:
		return nil, fmt.Errorf("jwt claim %q must be an array of strings", key)
	}
	return dedupeStrings(out), nil
}

func resolveMappedRole(claims jwt.MapClaims, roleClaim, rolesClaim string, mapping map[string]string) (string, bool) {
	best := ""
	consider := func(raw string) {
		if mapped, ok := mapping[strings.TrimSpace(raw)]; ok && roleRank(mapped) > roleRank(best) {
			best = mapped
		}
	}
	if raw, exists := claims[roleClaim]; exists && raw != nil {
		if s, ok := raw.(string); ok {
			consider(s)
		}
	}
	if rolesClaim != "" {
		if raw, exists := claims[rolesClaim]; exists && raw != nil {
			switch items := raw.(type) {
			case []any:
				for _, item := range items {
					if s, ok := item.(string); ok {
						consider(s)
					}
				}
			case []string:
				for _, s := range items {
					consider(s)
				}
			}
		}
	}
	return best, best != ""
}
