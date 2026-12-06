package api

import (
	"context"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/authkit"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type authKitDirectoryFake struct {
	users []authkit.User
}

func (f authKitDirectoryFake) DirectoryUser(_ context.Context, id string) (authkit.User, error) {
	for _, user := range f.users {
		if user.ID == id {
			return user, nil
		}
	}
	return authkit.User{}, authkit.ErrIdentityNotFound
}

func (f authKitDirectoryFake) DirectoryUsers(context.Context) ([]authkit.User, error) {
	return append([]authkit.User(nil), f.users...), nil
}

func TestAuthKitIdentityDirectoryMapsUsersAndGroups(t *testing.T) {
	directory := AuthKitIdentityDirectory(authKitDirectoryFake{users: []authkit.User{
		{
			ID: "usr-42-active", TenantID: "42", Name: "Active",
			Role: "user", Scope: "east", Active: true,
			Groups: []string{"tenant-42", "builders"},
		},
		{
			ID: "usr-42-disabled", TenantID: "42", Name: "Disabled",
			Role: "user", Scope: "east", Active: false,
			Groups: []string{"tenant-42"},
		},
		{
			ID: "usr-43", TenantID: "43", Name: "Other",
			Role: "admin", Scope: "west", Active: true,
			Groups: []string{"tenant-43"},
		},
	}})

	user, ok, err := directory.GetUser(context.Background(), "42", "usr-42-active")
	if err != nil || !ok || user.Status != governance.DirectoryStatusActive ||
		user.Source != "Cognara AuthKit" {
		t.Fatalf("active user mapping failed: %+v %v %v", user, ok, err)
	}
	disabled, ok, err := directory.GetUser(context.Background(), "42", "usr-42-disabled")
	if err != nil || !ok || disabled.Status != governance.DirectoryStatusDisabled {
		t.Fatalf("disabled user mapping failed: %+v %v %v", disabled, ok, err)
	}
	if _, ok, err := directory.GetUser(context.Background(), "43", "usr-42-active"); err != nil || ok {
		t.Fatal("cross-tenant user lookup was not hidden")
	}

	users, err := directory.ListUsers(context.Background(), "42")
	if err != nil || len(users) != 2 || users[0].TenantID != "42" || users[1].TenantID != "42" {
		t.Fatalf("tenant user listing failed: %+v %v", users, err)
	}
	group, ok, err := directory.GetGroup(context.Background(), "42", "tenant-42")
	if err != nil || !ok || group.Members != 1 || group.Status != governance.DirectoryStatusActive {
		t.Fatalf("group mapping failed: %+v %v %v", group, ok, err)
	}
	groups, err := directory.ListGroups(context.Background(), "42")
	if err != nil || len(groups) != 2 || groups[0].ID != "builders" || groups[1].ID != "tenant-42" {
		t.Fatalf("group listing failed: %+v %v", groups, err)
	}
	roles, err := directory.ListRoles(context.Background(), "42")
	if err != nil || len(roles) != 3 {
		t.Fatalf("role listing failed: %+v %v", roles, err)
	}
}
