package api

import (
	"errors"
	"net/http"

	"go.uber.org/dig"

	"github.com/Tencent/WeKnora/internal/platform/adapters/host"
)

// RegisterFormalSessions installs the optional application session provider on
// the base container before the formal host resolves its router.
func RegisterFormalSessions(container *dig.Container, server *Server) error {
	return container.Provide(func() (*host.ApplicationSessions, error) {
		handler, err := server.FormalSessionHandler()
		if err != nil {
			return nil, err
		}
		return &host.ApplicationSessions{Handler: handler}, nil
	})
}

// FormalSessionHandler assembles the F/G endpoint once at host startup, with
// the formal host's identity resolver and the configured F/G dependencies.
func (s *Server) FormalSessionHandler() (http.Handler, error) {
	if s == nil || s.Store == nil || s.Client == nil {
		return nil, errors.New("formal F/G sessions require a store and a cognitive client")
	}
	if s.AllowDemoIdentities || s.ResolveBrowserIdentity == nil {
		return nil, errors.New("formal F/G sessions require a host identity resolver and disabled demo identities")
	}
	return s.Handler(), nil
}
