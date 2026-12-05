package authkit

import (
	"crypto/rand"
	"encoding/base64"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"
)

const (
	DefaultAccessTTL  = 30 * time.Minute
	DefaultRefreshTTL = 7 * 24 * time.Hour
	DefaultStateTTL   = 10 * time.Minute
)

// Config contains only AuthKit-owned settings. User, tenant and role storage
// are provided through Store and claim mapping, never through WeKnora services.
type Config struct {
	Enabled bool

	IssuerURL         string
	ClientID          string
	ClientSecret      string
	RedirectURL       string
	PostLoginURL      string
	ErrorRedirectURL  string
	ProviderName      string
	Scopes            []string
	DefaultTenantID   string
	AllowedTenantIDs  []string
	DefaultScope      string
	TenantClaim       string
	RoleClaim         string
	GroupsClaim       string
	NameClaim         string
	EmailClaim        string
	JWTIssuer         string
	JWTAudience       string
	JWTKey            []byte
	StateKey          []byte
	StorePath         string
	AccessTTL         time.Duration
	RefreshTTL        time.Duration
	StateTTL          time.Duration
	CookieSecure      bool
	AllowInsecureHTTP bool
	AllowProvisioning bool
	HTTPClient        *http.Client
}

func DefaultConfig() Config {
	return Config{
		PostLoginURL:      "/auth/oidc/complete",
		ErrorRedirectURL:  "/login",
		ProviderName:      "企业 OIDC",
		Scopes:            []string{"openid", "profile", "email"},
		DefaultScope:      "east",
		TenantClaim:       "tenant_id",
		RoleClaim:         "role",
		GroupsClaim:       "groups",
		NameClaim:         "name",
		EmailClaim:        "email",
		JWTIssuer:         "cognara-authkit",
		AccessTTL:         DefaultAccessTTL,
		RefreshTTL:        DefaultRefreshTTL,
		StateTTL:          DefaultStateTTL,
		CookieSecure:      true,
		AllowProvisioning: true,
	}
}

func ConfigFromEnv(getenv func(string) string) (Config, error) {
	cfg := DefaultConfig()
	rawEnabled := strings.TrimSpace(getenv("COGNARA_AUTHKIT_ENABLED"))
	if rawEnabled == "" {
		return cfg, nil
	}
	enabled, err := parseBool(rawEnabled)
	if err != nil {
		return Config{}, fmt.Errorf("COGNARA_AUTHKIT_ENABLED: %w", err)
	}
	cfg.Enabled = enabled
	if !enabled {
		return cfg, nil
	}

	cfg.IssuerURL = strings.TrimSpace(getenv("COGNARA_AUTHKIT_ISSUER_URL"))
	cfg.ClientID = strings.TrimSpace(getenv("COGNARA_AUTHKIT_CLIENT_ID"))
	cfg.ClientSecret = strings.TrimSpace(getenv("COGNARA_AUTHKIT_CLIENT_SECRET"))
	cfg.RedirectURL = strings.TrimSpace(getenv("COGNARA_AUTHKIT_REDIRECT_URL"))
	cfg.PostLoginURL = envDefault(getenv, "COGNARA_AUTHKIT_POST_LOGIN_URL", cfg.PostLoginURL)
	cfg.ErrorRedirectURL = envDefault(getenv, "COGNARA_AUTHKIT_ERROR_REDIRECT_URL", cfg.ErrorRedirectURL)
	cfg.ProviderName = envDefault(getenv, "COGNARA_AUTHKIT_PROVIDER_NAME", cfg.ProviderName)
	cfg.DefaultTenantID = strings.TrimSpace(getenv("COGNARA_AUTHKIT_DEFAULT_TENANT_ID"))
	if rawTenants := strings.TrimSpace(getenv("COGNARA_AUTHKIT_ALLOWED_TENANT_IDS")); rawTenants != "" {
		cfg.AllowedTenantIDs = splitCSV(rawTenants)
	}
	cfg.DefaultScope = envDefault(getenv, "COGNARA_AUTHKIT_DEFAULT_SCOPE", cfg.DefaultScope)
	cfg.TenantClaim = envDefault(getenv, "COGNARA_AUTHKIT_TENANT_CLAIM", cfg.TenantClaim)
	cfg.RoleClaim = envDefault(getenv, "COGNARA_AUTHKIT_ROLE_CLAIM", cfg.RoleClaim)
	cfg.GroupsClaim = envDefault(getenv, "COGNARA_AUTHKIT_GROUPS_CLAIM", cfg.GroupsClaim)
	cfg.NameClaim = envDefault(getenv, "COGNARA_AUTHKIT_NAME_CLAIM", cfg.NameClaim)
	cfg.EmailClaim = envDefault(getenv, "COGNARA_AUTHKIT_EMAIL_CLAIM", cfg.EmailClaim)
	cfg.JWTIssuer = envDefault(getenv, "COGNARA_AUTHKIT_JWT_ISSUER", cfg.JWTIssuer)
	cfg.JWTAudience = strings.TrimSpace(getenv("COGNARA_AUTHKIT_JWT_AUDIENCE"))
	cfg.StorePath = strings.TrimSpace(getenv("COGNARA_AUTHKIT_STORE_PATH"))
	if rawScopes := strings.TrimSpace(getenv("COGNARA_AUTHKIT_SCOPES")); rawScopes != "" {
		cfg.Scopes = strings.Fields(strings.ReplaceAll(rawScopes, ",", " "))
	}
	if cfg.JWTKey, err = decodeKey(getenv("COGNARA_AUTHKIT_JWT_KEY")); err != nil {
		return Config{}, fmt.Errorf("COGNARA_AUTHKIT_JWT_KEY: %w", err)
	}
	if cfg.StateKey, err = decodeKey(getenv("COGNARA_AUTHKIT_STATE_KEY")); err != nil {
		return Config{}, fmt.Errorf("COGNARA_AUTHKIT_STATE_KEY: %w", err)
	}
	if cfg.AccessTTL, err = envDuration(getenv, "COGNARA_AUTHKIT_ACCESS_TTL", cfg.AccessTTL); err != nil {
		return Config{}, err
	}
	if cfg.RefreshTTL, err = envDuration(getenv, "COGNARA_AUTHKIT_REFRESH_TTL", cfg.RefreshTTL); err != nil {
		return Config{}, err
	}
	if cfg.StateTTL, err = envDuration(getenv, "COGNARA_AUTHKIT_STATE_TTL", cfg.StateTTL); err != nil {
		return Config{}, err
	}
	if raw := strings.TrimSpace(getenv("COGNARA_AUTHKIT_COOKIE_SECURE")); raw != "" {
		if cfg.CookieSecure, err = parseBool(raw); err != nil {
			return Config{}, fmt.Errorf("COGNARA_AUTHKIT_COOKIE_SECURE: %w", err)
		}
	}
	if raw := strings.TrimSpace(getenv("COGNARA_AUTHKIT_ALLOW_INSECURE_HTTP")); raw != "" {
		if cfg.AllowInsecureHTTP, err = parseBool(raw); err != nil {
			return Config{}, fmt.Errorf("COGNARA_AUTHKIT_ALLOW_INSECURE_HTTP: %w", err)
		}
	}
	if raw := strings.TrimSpace(getenv("COGNARA_AUTHKIT_PROVISION_USERS")); raw != "" {
		if cfg.AllowProvisioning, err = parseBool(raw); err != nil {
			return Config{}, fmt.Errorf("COGNARA_AUTHKIT_PROVISION_USERS: %w", err)
		}
	}
	if err := cfg.Validate(); err != nil {
		return Config{}, err
	}
	if cfg.StorePath == "" {
		return Config{}, errors.New("COGNARA_AUTHKIT_STORE_PATH is required")
	}
	return cfg, nil
}

func (c Config) Validate() error {
	if !c.Enabled {
		return nil
	}
	if c.IssuerURL == "" || c.ClientID == "" || c.RedirectURL == "" {
		return errors.New("AuthKit requires issuer, client_id and redirect_url")
	}
	if err := validateEndpoint("issuer", c.IssuerURL, c.AllowInsecureHTTP); err != nil {
		return err
	}
	if err := validateEndpoint("redirect_url", c.RedirectURL, c.AllowInsecureHTTP); err != nil {
		return err
	}
	if !safeRelativePath(c.PostLoginURL) || !safeRelativePath(c.ErrorRedirectURL) {
		return errors.New("AuthKit post/error redirects must be same-origin absolute paths")
	}
	if len(c.JWTKey) < 32 || len(c.StateKey) < 32 {
		return errors.New("AuthKit JWT and state keys must each contain at least 32 bytes")
	}
	if c.JWTIssuer == "" || c.JWTAudienceValue() == "" {
		return errors.New("AuthKit requires JWT issuer and audience")
	}
	if c.AccessTTL <= 0 || c.RefreshTTL <= c.AccessTTL || c.StateTTL <= 0 || c.StateTTL > 15*time.Minute {
		return errors.New("AuthKit token or state TTL is invalid")
	}
	if !c.AllowInsecureHTTP && !c.CookieSecure {
		return errors.New("AuthKit secure deployments require secure cookies")
	}
	for _, tenant := range c.AllowedTenantIDs {
		if strings.TrimSpace(tenant) == "" {
			return errors.New("AuthKit allowed tenant list contains an empty value")
		}
	}
	return nil
}

func (c Config) JWTAudienceValue() string {
	if strings.TrimSpace(c.JWTAudience) != "" {
		return strings.TrimSpace(c.JWTAudience)
	}
	return strings.TrimSpace(c.ClientID)
}

func envDefault(getenv func(string) string, name, fallback string) string {
	if value := strings.TrimSpace(getenv(name)); value != "" {
		return value
	}
	return fallback
}

func parseBool(raw string) (bool, error) {
	switch strings.ToLower(strings.TrimSpace(raw)) {
	case "true", "1", "yes":
		return true, nil
	case "false", "0", "no":
		return false, nil
	default:
		return false, errors.New("expected boolean true/false")
	}
}

func envDuration(getenv func(string) string, name string, fallback time.Duration) (time.Duration, error) {
	raw := strings.TrimSpace(getenv(name))
	if raw == "" {
		return fallback, nil
	}
	value, err := time.ParseDuration(raw)
	if err != nil {
		return 0, fmt.Errorf("%s: %w", name, err)
	}
	return value, nil
}

func decodeKey(raw string) ([]byte, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil, nil
	}
	if strings.HasPrefix(raw, "base64:") {
		value, err := base64.StdEncoding.DecodeString(strings.TrimPrefix(raw, "base64:"))
		if err != nil {
			return nil, errors.New("invalid base64 key")
		}
		return value, nil
	}
	return []byte(raw), nil
}

func validateEndpoint(label, raw string, allowHTTP bool) error {
	parsed, err := url.Parse(raw)
	if err != nil || parsed.Host == "" {
		return fmt.Errorf("AuthKit %s is invalid", label)
	}
	if parsed.Scheme == "https" {
		return nil
	}
	if allowHTTP && parsed.Scheme == "http" {
		return nil
	}
	return fmt.Errorf("AuthKit %s requires HTTPS", label)
}

func safeRelativePath(raw string) bool {
	if !strings.HasPrefix(raw, "/") || strings.HasPrefix(raw, "//") ||
		strings.ContainsAny(raw, "\r\n\\") {
		return false
	}
	parsed, err := url.Parse(raw)
	return err == nil && !parsed.IsAbs() && parsed.Host == "" && parsed.Path == raw
}

func randomToken(bytes int) (string, error) {
	value := make([]byte, bytes)
	if _, err := rand.Read(value); err != nil {
		return "", err
	}
	return base64.RawURLEncoding.EncodeToString(value), nil
}

func parseIntValue(value any) string {
	switch typed := value.(type) {
	case string:
		return strings.TrimSpace(typed)
	case float64:
		return strconv.FormatInt(int64(typed), 10)
	case int64:
		return strconv.FormatInt(typed, 10)
	case int:
		return strconv.Itoa(typed)
	default:
		return ""
	}
}

func splitCSV(raw string) []string {
	parts := strings.Split(raw, ",")
	values := make([]string, 0, len(parts))
	for _, part := range parts {
		if value := strings.TrimSpace(part); value != "" {
			values = append(values, value)
		}
	}
	return values
}
