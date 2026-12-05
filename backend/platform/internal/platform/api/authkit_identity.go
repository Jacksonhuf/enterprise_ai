package api

import (
	"errors"
	"net/http"

	"github.com/Tencent/WeKnora/internal/platform/authkit"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type authKitAuthenticator interface {
	Authenticate(*http.Request) (authkit.User, error)
}

func AuthKitIdentityResolver(kit authKitAuthenticator) func(*http.Request) (governance.Principal, error) {
	if kit == nil {
		return nil
	}
	return func(r *http.Request) (governance.Principal, error) {
		user, err := kit.Authenticate(r)
		if err != nil {
			return governance.Principal{}, errors.New("AuthKit authentication failed")
		}
		return governance.Principal{
			TenantID: user.TenantID, UserID: user.ID, Name: user.Name,
			Role: user.Role, Scope: user.Scope, Groups: append([]string(nil), user.Groups...),
			Audience: "cognitive-business",
		}, nil
	}
}
