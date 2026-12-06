package api

import (
	"context"
	"errors"
	"sort"
	"strings"

	"github.com/Tencent/WeKnora/internal/platform/authkit"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type authKitUserSource interface {
	DirectoryUser(context.Context, string) (authkit.User, error)
	DirectoryUsers(context.Context) ([]authkit.User, error)
}

type authKitDirectoryAdapter struct {
	source authKitUserSource
}

// AuthKitIdentityDirectory exposes the application-owned AuthKit user store to
// F/G governance without reintroducing a dependency on the WeKnora user service.
func AuthKitIdentityDirectory(source authKitUserSource) governance.IdentityDirectory {
	return &authKitDirectoryAdapter{source: source}
}

func (d *authKitDirectoryAdapter) GetUser(
	ctx context.Context, tenantID, userID string,
) (governance.DirectoryUser, bool, error) {
	user, err := d.source.DirectoryUser(ctx, strings.TrimSpace(userID))
	if errors.Is(err, authkit.ErrIdentityNotFound) {
		return governance.DirectoryUser{}, false, nil
	}
	if err != nil {
		return governance.DirectoryUser{}, false, err
	}
	if user.TenantID != tenantID {
		return governance.DirectoryUser{}, false, nil
	}
	return directoryUser(user), true, nil
}

func (d *authKitDirectoryAdapter) ListUsers(
	ctx context.Context, tenantID string,
) ([]governance.DirectoryUser, error) {
	users, err := d.source.DirectoryUsers(ctx)
	if err != nil {
		return nil, err
	}
	out := make([]governance.DirectoryUser, 0, len(users))
	for _, user := range users {
		if user.TenantID == tenantID {
			out = append(out, directoryUser(user))
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ID < out[j].ID })
	return out, nil
}

func (d *authKitDirectoryAdapter) GetGroup(
	ctx context.Context, tenantID, groupID string,
) (governance.DirectoryGroup, bool, error) {
	groups, err := d.ListGroups(ctx, tenantID)
	if err != nil {
		return governance.DirectoryGroup{}, false, err
	}
	for _, group := range groups {
		if group.ID == groupID {
			return group, true, nil
		}
	}
	return governance.DirectoryGroup{}, false, nil
}

func (d *authKitDirectoryAdapter) ListGroups(
	ctx context.Context, tenantID string,
) ([]governance.DirectoryGroup, error) {
	users, err := d.source.DirectoryUsers(ctx)
	if err != nil {
		return nil, err
	}
	type groupState struct {
		members int
		active  bool
	}
	byID := map[string]groupState{}
	for _, user := range users {
		if user.TenantID != tenantID {
			continue
		}
		for _, groupID := range user.Groups {
			state := byID[groupID]
			if user.Active {
				state.members++
				state.active = true
			}
			byID[groupID] = state
		}
	}
	out := make([]governance.DirectoryGroup, 0, len(byID))
	for id, state := range byID {
		status := governance.DirectoryStatusDisabled
		if state.active {
			status = governance.DirectoryStatusActive
		}
		out = append(out, governance.DirectoryGroup{
			ID: id, TenantID: tenantID, Name: id, Members: state.members,
			Status: status, Source: "Cognara AuthKit",
		})
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ID < out[j].ID })
	return out, nil
}

func (d *authKitDirectoryAdapter) ListRoles(
	_ context.Context, tenantID string,
) ([]governance.DirectoryRole, error) {
	if !governance.ValidCanonicalTenantID(tenantID) {
		return nil, errors.New("invalid tenant id")
	}
	return governance.DefaultDirectoryRoles(), nil
}

func directoryUser(user authkit.User) governance.DirectoryUser {
	status := governance.DirectoryStatusDisabled
	if user.Active {
		status = governance.DirectoryStatusActive
	}
	return governance.DirectoryUser{
		ID: user.ID, TenantID: user.TenantID, Name: user.Name,
		Role: user.Role, Scope: user.Scope,
		Groups: append([]string(nil), user.Groups...),
		Status: status, Source: "Cognara AuthKit",
	}
}
