package authkit

import (
	"strings"
)

type oidcClaims map[string]any

func (c oidcClaims) string(name string) string {
	if name == "" {
		return ""
	}
	return parseIntValue(c[name])
}

func (c oidcClaims) groups(name string) []string {
	value, ok := c[name]
	if !ok {
		return nil
	}
	switch typed := value.(type) {
	case []any:
		groups := make([]string, 0, len(typed))
		for _, item := range typed {
			if group := parseIntValue(item); group != "" {
				groups = append(groups, group)
			}
		}
		return groups
	case []string:
		return append([]string(nil), typed...)
	case string:
		if strings.TrimSpace(typed) == "" {
			return nil
		}
		return strings.Fields(strings.ReplaceAll(typed, ",", " "))
	default:
		return nil
	}
}

func mapIdentity(cfg Config, issuer, subject string, claims oidcClaims) (Identity, error) {
	tenantID := claims.string(cfg.TenantClaim)
	if tenantID == "" {
		tenantID = cfg.DefaultTenantID
	}
	if tenantID == "" || subject == "" {
		return Identity{}, ErrIdentityDisabled
	}
	if len(cfg.AllowedTenantIDs) > 0 && !contains(cfg.AllowedTenantIDs, tenantID) {
		return Identity{}, ErrIdentityNotAllowed
	}
	role := normalizeRole(claims.string(cfg.RoleClaim))
	return Identity{
		Issuer: issuer, Subject: subject,
		Email: claims.string(cfg.EmailClaim), Name: claims.string(cfg.NameClaim),
		TenantID: tenantID, Role: role,
		Scope:  firstNonEmpty(cfg.DefaultScope, "default"),
		Groups: claims.groups(cfg.GroupsClaim),
	}, nil
}

func contains(values []string, wanted string) bool {
	for _, value := range values {
		if value == wanted {
			return true
		}
	}
	return false
}

func normalizeRole(role string) string {
	switch strings.ToLower(strings.TrimSpace(role)) {
	case "admin", "owner", "tenant_admin", "tenant-owner":
		return "admin"
	case "engineer", "contributor", "builder":
		return "engineer"
	default:
		return "user"
	}
}
