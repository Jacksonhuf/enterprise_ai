package governance

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"sort"
	"strings"
	"sync"
	"time"
)

const (
	DirectoryStatusActive   = "ACTIVE"
	DirectoryStatusDisabled = "DISABLED"

	maxDirectoryResponseBytes = 1 << 20 // 1 MiB
)

// DirectoryUser describes a user provisioned in the shared enterprise identity source.
type DirectoryUser struct {
	ID       string   `json:"id"`
	TenantID string   `json:"tenant_id"`
	Name     string   `json:"name"`
	Role     string   `json:"role"`
	Scope    string   `json:"scope"`
	Groups   []string `json:"groups"`
	Status   string   `json:"status"` // ACTIVE | DISABLED
	Source   string   `json:"source"`
}

// DirectoryGroup describes a tenant-scoped group in the shared enterprise identity source.
type DirectoryGroup struct {
	ID       string `json:"id"`
	TenantID string `json:"tenant_id"`
	Name     string `json:"name"`
	Members  int    `json:"members"`
	Status   string `json:"status"` // ACTIVE | DISABLED
	Source   string `json:"source"`
}

// DirectoryRole describes a role definition exposed by the shared identity source.
type DirectoryRole struct {
	ID         string `json:"id"`
	Name       string `json:"name"`
	Operations string `json:"operations"`
	Scope      string `json:"scope"`
}

// IdentityDirectory is the R10 port for querying users, groups, group memberships,
// and roles from a shared enterprise identity source (or an explicit mock adapter).
// Any non-nil error MUST be treated as fail-closed by callers.
type IdentityDirectory interface {
	GetUser(ctx context.Context, tenantID, userID string) (DirectoryUser, bool, error)
	ListUsers(ctx context.Context, tenantID string) ([]DirectoryUser, error)
	GetGroup(ctx context.Context, tenantID, groupID string) (DirectoryGroup, bool, error)
	ListGroups(ctx context.Context, tenantID string) ([]DirectoryGroup, error)
	ListRoles(ctx context.Context, tenantID string) ([]DirectoryRole, error)
}

func normalizeDirectoryStatus(status string) string {
	switch strings.ToUpper(strings.TrimSpace(status)) {
	case "", DirectoryStatusActive, "ENABLED", "启用":
		return DirectoryStatusActive
	case DirectoryStatusDisabled, "INACTIVE", "SUSPENDED", "禁用":
		return DirectoryStatusDisabled
	default:
		return DirectoryStatusDisabled
	}
}

func dedupeStrings(values []string) []string {
	if len(values) == 0 {
		return nil
	}
	seen := make(map[string]bool, len(values))
	out := make([]string, 0, len(values))
	for _, raw := range values {
		v := strings.TrimSpace(raw)
		if v == "" || seen[v] {
			continue
		}
		seen[v] = true
		out = append(out, v)
	}
	sort.Strings(out)
	return out
}

func defaultDirectoryRoles() []DirectoryRole {
	return []DirectoryRole{
		{ID: "user", Name: "普通业务用户", Operations: "已授权应用使用", Scope: "当前企业与数据范围"},
		{ID: "engineer", Name: "AI应用开发者", Operations: "应用配置、发布与能力引用", Scope: "当前企业"},
		{ID: "admin", Name: "企业与平台管理员", Operations: "身份授权与公共配置", Scope: "管理权不等于全部数据权"},
	}
}

func DefaultDirectoryRoles() []DirectoryRole {
	roles := defaultDirectoryRoles()
	out := make([]DirectoryRole, len(roles))
	copy(out, roles)
	return out
}

// MemoryIdentityDirectory is a thread-safe in-memory IdentityDirectory adapter
// suitable for shared-identity mock integration, dynamic group-change testing,
// and local verification without hardcoded demo identities.
type MemoryIdentityDirectory struct {
	mu     sync.RWMutex
	users  map[string]map[string]DirectoryUser  // tenantID -> userID -> user
	groups map[string]map[string]DirectoryGroup // tenantID -> groupID -> group
	roles  map[string][]DirectoryRole           // tenantID -> roles
	source string
}

func NewMemoryIdentityDirectory(source string) *MemoryIdentityDirectory {
	src := strings.TrimSpace(source)
	if src == "" {
		src = "共享身份源"
	}
	return &MemoryIdentityDirectory{
		users:  map[string]map[string]DirectoryUser{},
		groups: map[string]map[string]DirectoryGroup{},
		roles:  map[string][]DirectoryRole{},
		source: src,
	}
}

func (d *MemoryIdentityDirectory) UpsertUser(u DirectoryUser) error {
	if !ValidCanonicalTenantID(u.TenantID) {
		return fmt.Errorf("invalid tenant id %q", u.TenantID)
	}
	u.ID = strings.TrimSpace(u.ID)
	if !validSubject(u.ID) {
		return fmt.Errorf("invalid user id %q", u.ID)
	}
	u.Role = strings.TrimSpace(u.Role)
	if u.Role != "" && !isValidFGRole(u.Role) {
		return fmt.Errorf("invalid role %q", u.Role)
	}
	u.Name = strings.TrimSpace(u.Name)
	if u.Name == "" {
		u.Name = u.ID
	}
	u.Scope = strings.TrimSpace(u.Scope)
	u.Status = normalizeDirectoryStatus(u.Status)
	if strings.TrimSpace(u.Source) == "" {
		u.Source = d.source
	}
	u.Groups = dedupeStrings(u.Groups)

	d.mu.Lock()
	defer d.mu.Unlock()
	if d.users[u.TenantID] == nil {
		d.users[u.TenantID] = map[string]DirectoryUser{}
	}
	d.users[u.TenantID][u.ID] = u
	return nil
}

func (d *MemoryIdentityDirectory) SetUserStatus(tenantID, userID, status string) error {
	d.mu.Lock()
	defer d.mu.Unlock()
	byTenant := d.users[tenantID]
	if byTenant == nil {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	u, ok := byTenant[userID]
	if !ok {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	u.Status = normalizeDirectoryStatus(status)
	byTenant[userID] = u
	return nil
}

func (d *MemoryIdentityDirectory) UpsertGroup(g DirectoryGroup) error {
	if !ValidCanonicalTenantID(g.TenantID) {
		return fmt.Errorf("invalid tenant id %q", g.TenantID)
	}
	g.ID = strings.TrimSpace(g.ID)
	if !validSubject(g.ID) {
		return fmt.Errorf("invalid group id %q", g.ID)
	}
	g.Name = strings.TrimSpace(g.Name)
	if g.Name == "" {
		g.Name = g.ID
	}
	g.Status = normalizeDirectoryStatus(g.Status)
	if strings.TrimSpace(g.Source) == "" {
		g.Source = d.source
	}

	d.mu.Lock()
	defer d.mu.Unlock()
	if d.groups[g.TenantID] == nil {
		d.groups[g.TenantID] = map[string]DirectoryGroup{}
	}
	d.groups[g.TenantID][g.ID] = g
	return nil
}

func (d *MemoryIdentityDirectory) SetGroupStatus(tenantID, groupID, status string) error {
	d.mu.Lock()
	defer d.mu.Unlock()
	byTenant := d.groups[tenantID]
	if byTenant == nil {
		return fmt.Errorf("group %q not found in tenant %q", groupID, tenantID)
	}
	g, ok := byTenant[groupID]
	if !ok {
		return fmt.Errorf("group %q not found in tenant %q", groupID, tenantID)
	}
	g.Status = normalizeDirectoryStatus(status)
	byTenant[groupID] = g
	return nil
}

func (d *MemoryIdentityDirectory) AddUserToGroup(tenantID, userID, groupID string) error {
	d.mu.Lock()
	defer d.mu.Unlock()
	users := d.users[tenantID]
	if users == nil {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	u, ok := users[userID]
	if !ok {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	groups := d.groups[tenantID]
	if groups == nil {
		return fmt.Errorf("group %q not found in tenant %q", groupID, tenantID)
	}
	if _, ok := groups[groupID]; !ok {
		return fmt.Errorf("group %q not found in tenant %q", groupID, tenantID)
	}
	u.Groups = dedupeStrings(append(append([]string(nil), u.Groups...), groupID))
	users[userID] = u
	return nil
}

func (d *MemoryIdentityDirectory) RemoveUserFromGroup(tenantID, userID, groupID string) error {
	d.mu.Lock()
	defer d.mu.Unlock()
	users := d.users[tenantID]
	if users == nil {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	u, ok := users[userID]
	if !ok {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	next := make([]string, 0, len(u.Groups))
	for _, g := range u.Groups {
		if g != groupID {
			next = append(next, g)
		}
	}
	u.Groups = next
	users[userID] = u
	return nil
}

func (d *MemoryIdentityDirectory) SetUserGroups(tenantID, userID string, groupIDs []string) error {
	d.mu.Lock()
	defer d.mu.Unlock()
	users := d.users[tenantID]
	if users == nil {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	u, ok := users[userID]
	if !ok {
		return fmt.Errorf("user %q not found in tenant %q", userID, tenantID)
	}
	cleaned := dedupeStrings(groupIDs)
	groups := d.groups[tenantID]
	for _, gid := range cleaned {
		if groups == nil {
			return fmt.Errorf("group %q not found in tenant %q", gid, tenantID)
		}
		if _, ok := groups[gid]; !ok {
			return fmt.Errorf("group %q not found in tenant %q", gid, tenantID)
		}
	}
	u.Groups = cleaned
	users[userID] = u
	return nil
}

func (d *MemoryIdentityDirectory) SetRoles(tenantID string, roles []DirectoryRole) error {
	if !ValidCanonicalTenantID(tenantID) {
		return fmt.Errorf("invalid tenant id %q", tenantID)
	}
	d.mu.Lock()
	defer d.mu.Unlock()
	copied := make([]DirectoryRole, len(roles))
	copy(copied, roles)
	d.roles[tenantID] = copied
	return nil
}

func (d *MemoryIdentityDirectory) activeUserGroupsLocked(tenantID string, groups []string) []string {
	if len(groups) == 0 {
		return nil
	}
	tenantGroups := d.groups[tenantID]
	out := make([]string, 0, len(groups))
	for _, gid := range groups {
		if g, ok := tenantGroups[gid]; ok && g.Status == DirectoryStatusActive {
			out = append(out, gid)
		}
	}
	sort.Strings(out)
	return out
}

func (d *MemoryIdentityDirectory) GetUser(_ context.Context, tenantID, userID string) (DirectoryUser, bool, error) {
	if !ValidCanonicalTenantID(tenantID) || strings.TrimSpace(userID) == "" {
		return DirectoryUser{}, false, nil
	}
	d.mu.RLock()
	defer d.mu.RUnlock()
	u, ok := d.users[tenantID][userID]
	if !ok {
		return DirectoryUser{}, false, nil
	}
	u.Groups = d.activeUserGroupsLocked(tenantID, u.Groups)
	return u, true, nil
}

func (d *MemoryIdentityDirectory) ListUsers(_ context.Context, tenantID string) ([]DirectoryUser, error) {
	if !ValidCanonicalTenantID(tenantID) {
		return nil, fmt.Errorf("invalid tenant id %q", tenantID)
	}
	d.mu.RLock()
	defer d.mu.RUnlock()
	byTenant := d.users[tenantID]
	out := make([]DirectoryUser, 0, len(byTenant))
	for _, u := range byTenant {
		u.Groups = d.activeUserGroupsLocked(tenantID, u.Groups)
		out = append(out, u)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ID < out[j].ID })
	return out, nil
}

func (d *MemoryIdentityDirectory) countActiveMembersLocked(tenantID, groupID string) int {
	count := 0
	for _, u := range d.users[tenantID] {
		if u.Status != DirectoryStatusActive {
			continue
		}
		if HasGroup(u.Groups, groupID) {
			count++
		}
	}
	return count
}

func (d *MemoryIdentityDirectory) GetGroup(_ context.Context, tenantID, groupID string) (DirectoryGroup, bool, error) {
	if !ValidCanonicalTenantID(tenantID) || strings.TrimSpace(groupID) == "" {
		return DirectoryGroup{}, false, nil
	}
	d.mu.RLock()
	defer d.mu.RUnlock()
	g, ok := d.groups[tenantID][groupID]
	if !ok {
		return DirectoryGroup{}, false, nil
	}
	g.Members = d.countActiveMembersLocked(tenantID, g.ID)
	return g, true, nil
}

func (d *MemoryIdentityDirectory) ListGroups(_ context.Context, tenantID string) ([]DirectoryGroup, error) {
	if !ValidCanonicalTenantID(tenantID) {
		return nil, fmt.Errorf("invalid tenant id %q", tenantID)
	}
	d.mu.RLock()
	defer d.mu.RUnlock()
	byTenant := d.groups[tenantID]
	out := make([]DirectoryGroup, 0, len(byTenant))
	for _, g := range byTenant {
		g.Members = d.countActiveMembersLocked(tenantID, g.ID)
		out = append(out, g)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ID < out[j].ID })
	return out, nil
}

func (d *MemoryIdentityDirectory) ListRoles(_ context.Context, tenantID string) ([]DirectoryRole, error) {
	if !ValidCanonicalTenantID(tenantID) {
		return nil, fmt.Errorf("invalid tenant id %q", tenantID)
	}
	d.mu.RLock()
	defer d.mu.RUnlock()
	if custom, ok := d.roles[tenantID]; ok {
		out := make([]DirectoryRole, len(custom))
		copy(out, custom)
		return out, nil
	}
	return defaultDirectoryRoles(), nil
}

// HTTPDirectoryConfig configures a remote shared identity directory adapter.
type HTTPDirectoryConfig struct {
	BaseURL           string
	BearerToken       string
	Client            *http.Client
	AllowInsecureHTTP bool
}

// HTTPIdentityDirectory fetches live tenant-scoped users, groups, and roles
// from an external shared enterprise identity provider over HTTP(S).
type HTTPIdentityDirectory struct {
	baseURL     string
	bearerToken string
	client      *http.Client
}

func NewHTTPIdentityDirectory(cfg HTTPDirectoryConfig) (*HTTPIdentityDirectory, error) {
	raw := strings.TrimRight(strings.TrimSpace(cfg.BaseURL), "/")
	if raw == "" {
		return nil, errors.New("identity directory base url is required")
	}
	parsed, err := url.Parse(raw)
	if err != nil || parsed.Host == "" {
		return nil, errors.New("invalid identity directory base url")
	}
	scheme := strings.ToLower(parsed.Scheme)
	if scheme != "https" {
		if scheme != "http" || !cfg.AllowInsecureHTTP {
			return nil, errors.New("identity directory url must use https")
		}
	}
	client := cfg.Client
	if client == nil {
		client = &http.Client{
			Timeout: 5 * time.Second,
			CheckRedirect: func(*http.Request, []*http.Request) error {
				return errors.New("identity directory redirects are disallowed")
			},
		}
	}
	return &HTTPIdentityDirectory{
		baseURL:     raw,
		bearerToken: strings.TrimSpace(cfg.BearerToken),
		client:      client,
	}, nil
}

func (h *HTTPIdentityDirectory) getJSON(ctx context.Context, tenantID, path string, out any) (int, error) {
	if !ValidCanonicalTenantID(tenantID) {
		return 0, fmt.Errorf("invalid tenant id %q", tenantID)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, h.baseURL+path, nil)
	if err != nil {
		return 0, err
	}
	req.Header.Set("Accept", "application/json")
	req.Header.Set("X-Tenant-ID", tenantID)
	if h.bearerToken != "" {
		req.Header.Set("Authorization", "Bearer "+h.bearerToken)
	}
	resp, err := h.client.Do(req)
	if err != nil {
		return 0, err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return resp.StatusCode, nil
	}
	if resp.StatusCode != http.StatusOK {
		return resp.StatusCode, fmt.Errorf("identity directory returned HTTP %d", resp.StatusCode)
	}
	body, err := io.ReadAll(io.LimitReader(resp.Body, maxDirectoryResponseBytes+1))
	if err != nil {
		return resp.StatusCode, err
	}
	if len(body) > maxDirectoryResponseBytes {
		return resp.StatusCode, errors.New("identity directory response exceeds size limit")
	}
	if err := json.Unmarshal(body, out); err != nil {
		return resp.StatusCode, err
	}
	return resp.StatusCode, nil
}

func (h *HTTPIdentityDirectory) GetUser(ctx context.Context, tenantID, userID string) (DirectoryUser, bool, error) {
	if !validSubject(strings.TrimSpace(userID)) {
		return DirectoryUser{}, false, nil
	}
	var user DirectoryUser
	status, err := h.getJSON(ctx, tenantID, "/users/"+url.PathEscape(userID), &user)
	if err != nil {
		return DirectoryUser{}, false, err
	}
	if status == http.StatusNotFound {
		return DirectoryUser{}, false, nil
	}
	if user.TenantID != tenantID || user.ID != userID {
		return DirectoryUser{}, false, errors.New("identity directory user tenant/id mismatch")
	}
	user.Status = normalizeDirectoryStatus(user.Status)
	user.Groups = dedupeStrings(user.Groups)
	return user, true, nil
}

func (h *HTTPIdentityDirectory) ListUsers(ctx context.Context, tenantID string) ([]DirectoryUser, error) {
	var payload struct {
		Items []DirectoryUser `json:"items"`
	}
	status, err := h.getJSON(ctx, tenantID, "/users", &payload)
	if err != nil {
		return nil, err
	}
	if status == http.StatusNotFound {
		return nil, errors.New("identity directory users endpoint not found")
	}
	out := make([]DirectoryUser, 0, len(payload.Items))
	for _, u := range payload.Items {
		if u.TenantID != tenantID || !validSubject(u.ID) {
			return nil, errors.New("identity directory returned cross-tenant or invalid user")
		}
		u.Status = normalizeDirectoryStatus(u.Status)
		u.Groups = dedupeStrings(u.Groups)
		out = append(out, u)
	}
	return out, nil
}

func (h *HTTPIdentityDirectory) GetGroup(ctx context.Context, tenantID, groupID string) (DirectoryGroup, bool, error) {
	if !validSubject(strings.TrimSpace(groupID)) {
		return DirectoryGroup{}, false, nil
	}
	var group DirectoryGroup
	status, err := h.getJSON(ctx, tenantID, "/groups/"+url.PathEscape(groupID), &group)
	if err != nil {
		return DirectoryGroup{}, false, err
	}
	if status == http.StatusNotFound {
		return DirectoryGroup{}, false, nil
	}
	if group.TenantID != tenantID || group.ID != groupID {
		return DirectoryGroup{}, false, errors.New("identity directory group tenant/id mismatch")
	}
	group.Status = normalizeDirectoryStatus(group.Status)
	return group, true, nil
}

func (h *HTTPIdentityDirectory) ListGroups(ctx context.Context, tenantID string) ([]DirectoryGroup, error) {
	var payload struct {
		Items []DirectoryGroup `json:"items"`
	}
	status, err := h.getJSON(ctx, tenantID, "/groups", &payload)
	if err != nil {
		return nil, err
	}
	if status == http.StatusNotFound {
		return nil, errors.New("identity directory groups endpoint not found")
	}
	out := make([]DirectoryGroup, 0, len(payload.Items))
	for _, g := range payload.Items {
		if g.TenantID != tenantID || !validSubject(g.ID) {
			return nil, errors.New("identity directory returned cross-tenant or invalid group")
		}
		g.Status = normalizeDirectoryStatus(g.Status)
		out = append(out, g)
	}
	return out, nil
}

func (h *HTTPIdentityDirectory) ListRoles(ctx context.Context, tenantID string) ([]DirectoryRole, error) {
	var payload struct {
		Items []DirectoryRole `json:"items"`
	}
	status, err := h.getJSON(ctx, tenantID, "/roles", &payload)
	if err != nil {
		return nil, err
	}
	if status == http.StatusNotFound || len(payload.Items) == 0 {
		return defaultDirectoryRoles(), nil
	}
	return payload.Items, nil
}
