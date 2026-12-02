package api

import (
	"context"
	"fmt"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

const (
	applicationActionUse     = "application.use"
	applicationActionEdit    = "application.edit"
	applicationActionPublish = "application.publish"
)

func applicationGrantActionSupported(action string) bool {
	switch action {
	case applicationActionUse, applicationActionEdit, applicationActionPublish:
		return true
	default:
		return false
	}
}

func (s *Server) hasApplicationGrant(ctx context.Context, st app.State, p governance.Principal, a app.App, action string) bool {
	if a.TenantID != p.TenantID || a.ID == "" || p.UserID == "" || p.Scope == "" {
		return false
	}
	groups, active := s.effectiveGroups(ctx, p)
	if !active {
		return false
	}
	for _, g := range st.Grants {
		if !g.Active || g.TenantID != p.TenantID || g.ResourceType != "APPLICATION" ||
			g.ResourceID != a.ID || g.Action != action || g.Scope != p.Scope {
			continue
		}
		switch g.SubjectType {
		case "USER":
			if g.SubjectID == p.UserID {
				return true
			}
		case "GROUP":
			if governance.HasGroup(groups, g.SubjectID) {
				return true
			}
		}
	}
	return false
}

func (s *Server) canApplicationAction(ctx context.Context, st app.State, p governance.Principal, a app.App, action string) bool {
	if a.TenantID != p.TenantID {
		return false
	}
	if s.hasApplicationGrant(ctx, st, p, a, action) {
		return true
	}
	if s.ResolveBrowserIdentity != nil || s.hasApplicationManagementGrant(st, p, a) {
		return false
	}

	// Demo/validation hosts keep the pre-grant build-role behavior until the
	// production compatibility and grant backfill strategy is explicitly approved.
	return p.CanBuild()
}

func (s *Server) hasApplicationManagementGrant(st app.State, p governance.Principal, a app.App) bool {
	for _, g := range st.Grants {
		if g.TenantID == p.TenantID && g.ResourceType == "APPLICATION" && g.ResourceID == a.ID &&
			(g.Action == applicationActionEdit || g.Action == applicationActionPublish) {
			// Revoked rows intentionally keep the application on explicit-grant
			// enforcement so revocation cannot fall back to the legacy build role.
			return true
		}
	}
	return false
}

func (s *Server) canManageApplication(st app.State, p governance.Principal, a app.App) bool {
	ctx := context.Background()
	return s.canApplicationAction(ctx, st, p, a, applicationActionEdit) ||
		s.canApplicationAction(ctx, st, p, a, applicationActionPublish)
}

func (s *Server) canApplicationConfigurationResource(st app.State, p governance.Principal, a app.App, kind, id, action string) bool {
	if a.TenantID != p.TenantID {
		return false
	}
	referenced := false
	switch action {
	case "asset.context.read":
		if kind != "ASSET" {
			return false
		}
		for _, ref := range a.Draft.CapabilityRefs.AssetRefs {
			if ref.AssetID == id {
				referenced = true
				break
			}
		}
	case "reference.validate":
		if kind != "ASSET" && kind != "SERVICE" {
			return false
		}
		if kind == "ASSET" {
			for _, ref := range a.Draft.CapabilityRefs.AssetRefs {
				if ref.AssetID == id {
					referenced = true
					break
				}
			}
		} else {
			for _, ref := range a.Draft.CapabilityRefs.ServiceRefs {
				if ref.ServiceID == id {
					referenced = true
					break
				}
			}
		}
	default:
		return false
	}
	if !referenced {
		return false
	}
	ctx := context.Background()
	return s.canApplicationAction(ctx, st, p, a, applicationActionEdit) ||
		s.canApplicationAction(ctx, st, p, a, applicationActionPublish)
}

func applicationScopeRef(tenantID, scope string) string {
	return fmt.Sprintf("scope-%s-%s", scope, tenantID)
}

func (s *Server) requireApplicationAction(p governance.Principal, a app.App, action string) error {
	if s.canApplicationAction(context.Background(), s.Store.ReadOperational(), p, a, action) {
		return nil
	}
	switch action {
	case applicationActionEdit:
		return fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用编辑权限")
	case applicationActionPublish:
		return fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用发布权限")
	default:
		return fail(403, "AUTHORIZATION_DENIED", "当前账户没有应用管理权限")
	}
}
