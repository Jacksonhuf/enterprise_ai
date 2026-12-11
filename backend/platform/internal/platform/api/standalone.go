package api

import (
	"errors"
	"net/http"
	"os"
	"strings"
)

// StandaloneRuntime is an F/G HTTP runtime that does not register into the
// WeKnora dig container or cmd/server. AuthKit is mandatory.
//
// Phase 2 (#432): session, chat, continue-stream and cognitive routes are served
// directly from Server.Handler — no host.ApplicationSessions diversion.
type StandaloneRuntime struct {
	Handler http.Handler
	Cleanup func() error
}

// NewStandaloneRuntimeFromEnv builds a host-free Cognara server from the same
// COGNARA_FORMAL_* / COGNARA_AUTHKIT_* settings used by formal host wiring.
func NewStandaloneRuntimeFromEnv() (*StandaloneRuntime, error) {
	cfg, err := FormalPlatformConfigFromEnv()
	if err != nil {
		return nil, err
	}
	return NewStandaloneRuntime(cfg)
}

// NewStandaloneRuntime builds a host-free Cognara server. It refuses demo
// identities and WeKnora host-principal fallback, and assembles HTTP without
// wrapping through adapters/host.
func NewStandaloneRuntime(cfg FormalPlatformConfig) (*StandaloneRuntime, error) {
	if !cfg.Enabled {
		return nil, errors.New("cognara-server requires COGNARA_FORMAL_ENABLED=true")
	}
	if cfg.allowHostIdentityForTests {
		return nil, errors.New("cognara-server refuses WeKnora host identity fallback")
	}
	if err := cfg.Validate(); err != nil {
		return nil, err
	}
	directory, err := resolveFormalIdentityDirectory(cfg, nil, nil)
	if err != nil {
		return nil, err
	}
	runtime, err := assembleFormalHTTPRuntime(cfg, nil, nil, nil, directory)
	if err != nil {
		return nil, err
	}
	if runtime == nil || runtime.Handler == nil || runtime.Cleanup == nil {
		if runtime != nil && runtime.Cleanup != nil {
			_ = runtime.Cleanup()
		}
		return nil, errors.New("standalone runtime missing HTTP handler")
	}
	if !runtime.AuthKitEnabled {
		_ = runtime.Cleanup()
		return nil, errors.New("cognara-server requires standalone AuthKit; set COGNARA_AUTHKIT_ENABLED=true")
	}
	return &StandaloneRuntime{Handler: runtime.Handler, Cleanup: runtime.Cleanup}, nil
}

// StandaloneListenAddr returns COGNARA_LISTEN_ADDR or the loopback default.
// Production deployments must set an explicit address; the default stays local.
func StandaloneListenAddr() string {
	if addr := strings.TrimSpace(os.Getenv("COGNARA_LISTEN_ADDR")); addr != "" {
		return addr
	}
	return "127.0.0.1:8080"
}
