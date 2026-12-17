//go:build weknora_host_bridge

package api

import (
	"context"
	"errors"
	"sort"
	"strconv"
	"strings"

	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/types"
)

const (
	HostGroupTenantMembers  = "tenant-members"
	HostGroupTenantAdmins   = "tenant-admins"
	HostGroupTenantBuilders = "tenant-builders"
	HostGroupTenantViewers  = "tenant-viewers"
)

const defaultHostDirectorySource = "WeKnora 租户成员目录"

type hostGroupSpec struct {
	ID   string
	Name string
}

var canonicalHostGroups = []hostGroupSpec{
	{ID: HostGroupTenantMembers, Name: "企业全部成员"},
	{ID: HostGroupTenantAdmins, Name: "企业管理员组"},
	{ID: HostGroupTenantBuilders, Name: "应用构建组"},
	{ID: HostGroupTenantViewers, Name: "业务使用组"},
}

// HostIdentityDirectory adapts WeKnora's tenant_members and users repositories
// into the F/G governance.IdentityDirectory contract. All queries are strictly
// tenant-scoped and fail closed when a user is inactive, suspended, or missing.
type HostIdentityDirectory struct {
	members      legacyTenantMemberReader
	users        legacyUserReader
	defaultScope string
	sourceName   string
}

// NewHostIdentityDirectory builds a host-backed IdentityDirectory. Both
// repositories are required so membership and account active state stay in sync.
func NewHostIdentityDirectory(
	members legacyTenantMemberReader,
	users legacyUserReader,
	defaultScope string,
) (*HostIdentityDirectory, error) {
	if members == nil {
		return nil, errors.New("host identity directory requires tenant member repository")
	}
	if users == nil {
		return nil, errors.New("host identity directory requires user repository")
	}
	scope := strings.TrimSpace(defaultScope)
	if scope == "" {
		scope = defaultFormalScope
	}
	return &HostIdentityDirectory{
		members:      members,
		users:        users,
		defaultScope: scope,
		sourceName:   defaultHostDirectorySource,
	}, nil
}

func (d *HostIdentityDirectory) SourceName() string {
	return d.sourceName
}

func parseCanonicalHostTenantID(tenantID string) (uint64, bool) {
	if !governance.ValidCanonicalTenantID(tenantID) {
		return 0, false
	}
	parsed, err := strconv.ParseUint(tenantID, 10, 64)
	if err != nil || parsed == 0 {
		return 0, false
	}
	return parsed, true
}

func mapHostMemberRole(member *types.TenantMember, user *types.User) string {
	if user != nil && user.IsSystemAdmin {
		return "admin"
	}
	if member == nil {
		return "user"
	}
	switch member.Role {
	case types.TenantRoleOwner, types.TenantRoleAdmin:
		return "admin"
	case types.TenantRoleContributor:
		return "engineer"
	default:
		return "user"
	}
}

func hostGroupsForRole(role string) []string {
	switch role {
	case "admin":
		return []string{HostGroupTenantAdmins, HostGroupTenantBuilders, HostGroupTenantMembers}
	case "engineer":
		return []string{HostGroupTenantBuilders, HostGroupTenantMembers}
	default:
		return []string{HostGroupTenantMembers, HostGroupTenantViewers}
	}
}

func (d *HostIdentityDirectory) projectUser(
	tenantID string,
	member *types.TenantMember,
	user *types.User,
) governance.DirectoryUser {
	role := mapHostMemberRole(member, user)
	active := member != nil &&
		member.Status == types.TenantMemberStatusActive &&
		user != nil &&
		user.IsActive

	status := governance.DirectoryStatusDisabled
	var groups []string
	if active {
		status = governance.DirectoryStatusActive
		groups = hostGroupsForRole(role)
	}

	name := ""
	if user != nil {
		name = strings.TrimSpace(user.Username)
		if name == "" {
			name = strings.TrimSpace(user.Email)
		}
	}
	if name == "" && member != nil {
		name = member.UserID
	}

	return governance.DirectoryUser{
		ID:       member.UserID,
		TenantID: tenantID,
		Name:     name,
		Role:     role,
		Scope:    d.defaultScope,
		Groups:   groups,
		Status:   status,
		Source:   d.sourceName,
	}
}

func (d *HostIdentityDirectory) GetUser(
	ctx context.Context,
	tenantID, userID string,
) (governance.DirectoryUser, bool, error) {
	tid, ok := parseCanonicalHostTenantID(tenantID)
	if !ok {
		return governance.DirectoryUser{}, false, nil
	}
	uid := strings.TrimSpace(userID)
	if uid == "" {
		return governance.DirectoryUser{}, false, nil
	}
	member, err := d.members.Get(ctx, uid, tid)
	if err != nil {
		return governance.DirectoryUser{}, false, err
	}
	if member == nil {
		return governance.DirectoryUser{}, false, nil
	}
	usersByID, err := d.users.GetUsersByIDs(ctx, []string{uid})
	if err != nil {
		return governance.DirectoryUser{}, false, err
	}
	user := usersByID[uid]
	if user == nil {
		return governance.DirectoryUser{}, false, nil
	}
	return d.projectUser(tenantID, member, user), true, nil
}

func (d *HostIdentityDirectory) ListUsers(
	ctx context.Context,
	tenantID string,
) ([]governance.DirectoryUser, error) {
	tid, ok := parseCanonicalHostTenantID(tenantID)
	if !ok {
		return []governance.DirectoryUser{}, nil
	}
	members, err := d.members.ListByTenant(ctx, tid)
	if err != nil {
		return nil, err
	}
	if len(members) == 0 {
		return []governance.DirectoryUser{}, nil
	}
	userIDs := make([]string, 0, len(members))
	seen := make(map[string]struct{}, len(members))
	for _, m := range members {
		if m == nil || strings.TrimSpace(m.UserID) == "" {
			continue
		}
		if _, dup := seen[m.UserID]; dup {
			continue
		}
		seen[m.UserID] = struct{}{}
		userIDs = append(userIDs, m.UserID)
	}
	usersByID, err := d.users.GetUsersByIDs(ctx, userIDs)
	if err != nil {
		return nil, err
	}
	out := make([]governance.DirectoryUser, 0, len(members))
	for _, m := range members {
		if m == nil {
			continue
		}
		user := usersByID[m.UserID]
		if user == nil {
			continue
		}
		out = append(out, d.projectUser(tenantID, m, user))
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ID < out[j].ID })
	return out, nil
}

func (d *HostIdentityDirectory) GetGroup(
	ctx context.Context,
	tenantID, groupID string,
) (governance.DirectoryGroup, bool, error) {
	gid := strings.TrimSpace(groupID)
	if _, ok := parseCanonicalHostTenantID(tenantID); !ok || gid == "" {
		return governance.DirectoryGroup{}, false, nil
	}
	groups, err := d.ListGroups(ctx, tenantID)
	if err != nil {
		return governance.DirectoryGroup{}, false, err
	}
	for _, g := range groups {
		if g.ID == gid {
			return g, true, nil
		}
	}
	return governance.DirectoryGroup{}, false, nil
}

func (d *HostIdentityDirectory) ListGroups(
	ctx context.Context,
	tenantID string,
) ([]governance.DirectoryGroup, error) {
	if _, ok := parseCanonicalHostTenantID(tenantID); !ok {
		return []governance.DirectoryGroup{}, nil
	}
	users, err := d.ListUsers(ctx, tenantID)
	if err != nil {
		return nil, err
	}
	counts := make(map[string]int, len(canonicalHostGroups))
	for _, u := range users {
		if u.Status != governance.DirectoryStatusActive {
			continue
		}
		for _, gid := range u.Groups {
			counts[gid]++
		}
	}
	out := make([]governance.DirectoryGroup, 0, len(canonicalHostGroups))
	for _, spec := range canonicalHostGroups {
		out = append(out, governance.DirectoryGroup{
			ID:       spec.ID,
			TenantID: tenantID,
			Name:     spec.Name,
			Members:  counts[spec.ID],
			Status:   governance.DirectoryStatusActive,
			Source:   d.sourceName,
		})
	}
	return out, nil
}

func (d *HostIdentityDirectory) ListRoles(
	_ context.Context,
	tenantID string,
) ([]governance.DirectoryRole, error) {
	if _, ok := parseCanonicalHostTenantID(tenantID); !ok {
		return []governance.DirectoryRole{}, nil
	}
	return []governance.DirectoryRole{
		{
			ID:         "admin",
			Name:       "企业与平台管理员",
			Operations: "应用构建、发布、授权、例外处置、用量与审计、目录接入",
			Scope:      "当前企业",
		},
		{
			ID:         "engineer",
			Name:       "应用开发者",
			Operations: "查看资产与服务目录、创建编辑与发布应用",
			Scope:      "当前企业",
		},
		{
			ID:         "user",
			Name:       "业务用户",
			Operations: "使用已授权应用、查看会话记录与依据",
			Scope:      "当前企业",
		},
	}, nil
}
