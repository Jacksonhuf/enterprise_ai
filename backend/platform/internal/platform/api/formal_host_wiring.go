package api

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"

	"go.uber.org/dig"

	"github.com/Tencent/WeKnora/internal/platform/adapters/host"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/authkit"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/Tencent/WeKnora/internal/types/interfaces"
)

const (
	minFormalSigningKeyBytes = 16
	defaultFormalScope       = "east"
)

// FormalPlatformConfig holds validated production configuration for the
// standalone Cognara F/G process (cmd/cognara-server). Dig-based WeKnora host
// mixing is retired; RegisterFormalPlatform remains only for package tests.
type FormalPlatformConfig struct {
	Enabled                      bool
	StoreDriver                  string
	StorePath                    string
	MySQLDSN                     string
	PostgresDSN                  string
	CognitiveURL                 string
	ServiceToken                 string
	SigningKey                   []byte
	PreviousSigningKeys          [][]byte
	ModelConfigPath              string
	PlatformURL                  string
	PeerDeliveryURL              string
	CatalogMode                  string
	ABCBaseURL                   string
	DefaultScope                 string
	ListenAddr                   string
	InternalListenAddr           string
	StartOutboxWorker            bool
	IdentityDirURL               string
	IdentityDirToken             string
	IdentityDirAllowInsecureHTTP bool
	AuthProviderName             string
	SSOLoginURL                  string
	// allowHostIdentityForTests keeps legacy host-identity fixtures working
	// inside this package. Production callers cannot set this field, so a
	// formal runtime without standalone AuthKit always fails closed.
	allowHostIdentityForTests bool
}

// HostBrowserIdentityResolver translates the verified upstream WeKnora request
// context into an F/G governance.Principal. It fails closed whenever the host
// auth middleware has not authenticated a web user with a valid tenant ID.
func HostBrowserIdentityResolver(defaultScope string) func(*http.Request) (governance.Principal, error) {
	scope := strings.TrimSpace(defaultScope)
	if scope == "" {
		scope = defaultFormalScope
	}
	return func(r *http.Request) (governance.Principal, error) {
		ctx := r.Context()
		principal, ok := types.PrincipalFromContext(ctx)
		if !ok || principal.Type != types.PrincipalWebUser || strings.TrimSpace(principal.ID) == "" {
			return governance.Principal{}, errors.New("verified host web user principal required")
		}
		tenantID, ok := types.TenantIDFromContext(ctx)
		if !ok || tenantID == 0 {
			return governance.Principal{}, errors.New("verified host tenant id required")
		}
		role := mapHostRoleToCognitiveRole(ctx)
		return governance.Principal{
			TenantID: strconv.FormatUint(tenantID, 10),
			UserID:   principal.ID,
			Role:     role,
			Scope:    scope,
		}, nil
	}
}

func mapHostRoleToCognitiveRole(ctx context.Context) string {
	if types.IsSystemAdminFromContext(ctx) {
		return "admin"
	}
	switch types.TenantRoleFromContext(ctx) {
	case types.TenantRoleOwner, types.TenantRoleAdmin:
		return "admin"
	case types.TenantRoleContributor:
		return "engineer"
	default:
		return "user"
	}
}

// FormalPlatformConfigFromEnv parses and validates COGNARA_FORMAL_* environment
// variables. When COGNARA_FORMAL_ENABLED is unset or false, it returns Enabled: false
// with no error so the upstream host runs unchanged.
func FormalPlatformConfigFromEnv() (FormalPlatformConfig, error) {
	return parseFormalPlatformConfig(os.Getenv)
}

func parseFormalPlatformConfig(getenv func(string) string) (FormalPlatformConfig, error) {
	rawEnabled := strings.TrimSpace(getenv("COGNARA_FORMAL_ENABLED"))
	if rawEnabled == "" {
		return FormalPlatformConfig{Enabled: false}, nil
	}
	enabled, err := parseStrictBool(rawEnabled)
	if err != nil {
		return FormalPlatformConfig{}, fmt.Errorf("invalid COGNARA_FORMAL_ENABLED %q: %w", rawEnabled, err)
	}
	if !enabled {
		return FormalPlatformConfig{Enabled: false}, nil
	}

	driver := strings.ToLower(strings.TrimSpace(getenv("COGNARA_STORE_DRIVER")))
	if driver == "" {
		driver = "sqlite"
	}
	cfg := FormalPlatformConfig{
		Enabled:            true,
		StoreDriver:        driver,
		StorePath:          strings.TrimSpace(getenv("COGNARA_STORE_PATH")),
		MySQLDSN:           strings.TrimSpace(getenv("COGNARA_MYSQL_DSN")),
		PostgresDSN:        strings.TrimSpace(getenv("COGNARA_POSTGRES_DSN")),
		CognitiveURL:       strings.TrimSpace(getenv("COGNARA_COGNITIVE_URL")),
		ServiceToken:       strings.TrimSpace(getenv("COGNARA_SERVICE_TOKEN")),
		SigningKey:         []byte(strings.TrimSpace(getenv("COGNARA_SIGNING_KEY"))),
		ModelConfigPath:    strings.TrimSpace(getenv("COGNARA_MODEL_CONFIG")),
		PlatformURL:        strings.TrimSpace(getenv("COGNARA_PLATFORM_URL")),
		PeerDeliveryURL:    strings.TrimSpace(getenv("COGNARA_PEER_DELIVERY_URL")),
		CatalogMode:        strings.TrimSpace(getenv("FG_CATALOG_MODE")),
		ABCBaseURL:         strings.TrimSpace(getenv("ABC_BASE_URL")),
		DefaultScope:       strings.TrimSpace(getenv("COGNARA_DEFAULT_SCOPE")),
		ListenAddr:         strings.TrimSpace(getenv("COGNARA_LISTEN_ADDR")),
		InternalListenAddr: strings.TrimSpace(getenv("COGNARA_INTERNAL_LISTEN_ADDR")),
		StartOutboxWorker:  true,
		IdentityDirURL:     strings.TrimSpace(getenv("COGNARA_IDENTITY_DIR_URL")),
		IdentityDirToken:   strings.TrimSpace(getenv("COGNARA_IDENTITY_DIR_TOKEN")),
		AuthProviderName:   strings.TrimSpace(getenv("COGNARA_AUTH_PROVIDER_NAME")),
		SSOLoginURL:        strings.TrimSpace(getenv("COGNARA_SSO_LOGIN_URL")),
	}
	if cfg.ListenAddr == "" {
		cfg.ListenAddr = "127.0.0.1:8080"
	}
	if cfg.DefaultScope == "" {
		cfg.DefaultScope = defaultFormalScope
	}
	if rawPrevKeys := strings.TrimSpace(getenv("COGNARA_PREVIOUS_SIGNING_KEYS")); rawPrevKeys != "" {
		parts := strings.Split(rawPrevKeys, ",")
		cfg.PreviousSigningKeys = make([][]byte, 0, len(parts))
		for _, part := range parts {
			trimmed := strings.TrimSpace(part)
			if trimmed == "" {
				return FormalPlatformConfig{}, errors.New("COGNARA_PREVIOUS_SIGNING_KEYS contains an empty key entry")
			}
			cfg.PreviousSigningKeys = append(cfg.PreviousSigningKeys, []byte(trimmed))
		}
	}
	if rawAllowHTTP := strings.TrimSpace(getenv("COGNARA_IDENTITY_DIR_ALLOW_INSECURE_HTTP")); rawAllowHTTP != "" {
		allowHTTP, err := parseStrictBool(rawAllowHTTP)
		if err != nil {
			return FormalPlatformConfig{}, fmt.Errorf("invalid COGNARA_IDENTITY_DIR_ALLOW_INSECURE_HTTP %q: %w", rawAllowHTTP, err)
		}
		cfg.IdentityDirAllowInsecureHTTP = allowHTTP
	}
	if rawOutbox := strings.TrimSpace(getenv("COGNARA_OUTBOX_DELIVERY")); rawOutbox != "" {
		outboxEnabled, err := parseStrictBool(rawOutbox)
		if err != nil {
			return FormalPlatformConfig{}, fmt.Errorf("invalid COGNARA_OUTBOX_DELIVERY %q: %w", rawOutbox, err)
		}
		cfg.StartOutboxWorker = outboxEnabled
	}
	if err := cfg.Validate(); err != nil {
		return FormalPlatformConfig{}, err
	}
	return cfg, nil
}

func parseStrictBool(raw string) (bool, error) {
	switch strings.ToLower(strings.TrimSpace(raw)) {
	case "1", "true", "yes":
		return true, nil
	case "0", "false", "no":
		return false, nil
	default:
		return false, errors.New("expected boolean (true/false/1/0)")
	}
}

// Validate enforces fail-closed production requirements for formal host wiring.
func (c FormalPlatformConfig) Validate() error {
	if !c.Enabled {
		return nil
	}
	switch c.StoreDriver {
	case "json", "sqlite":
		if c.StorePath == "" {
			return fmt.Errorf("COGNARA_STORE_PATH is required when COGNARA_STORE_DRIVER=%s", c.StoreDriver)
		}
	case "mysql":
		if c.MySQLDSN == "" {
			return errors.New("COGNARA_MYSQL_DSN is required when COGNARA_STORE_DRIVER=mysql")
		}
	case "postgres":
		if c.PostgresDSN == "" {
			return errors.New("COGNARA_POSTGRES_DSN is required when COGNARA_STORE_DRIVER=postgres")
		}
	default:
		return fmt.Errorf("unsupported COGNARA_STORE_DRIVER %q", c.StoreDriver)
	}
	parsedURL, err := url.Parse(c.CognitiveURL)
	if err != nil || parsedURL == nil || (parsedURL.Scheme != "http" && parsedURL.Scheme != "https") || parsedURL.Host == "" {
		return errors.New("COGNARA_COGNITIVE_URL must be a valid http(s) URL")
	}
	if c.ServiceToken == "" {
		return errors.New("COGNARA_SERVICE_TOKEN is required when COGNARA_FORMAL_ENABLED=true")
	}
	if len(c.SigningKey) < minFormalSigningKeyBytes {
		return fmt.Errorf("COGNARA_SIGNING_KEY must be at least %d bytes", minFormalSigningKeyBytes)
	}
	for i, prev := range c.PreviousSigningKeys {
		if len(prev) < minFormalSigningKeyBytes {
			return fmt.Errorf("COGNARA_PREVIOUS_SIGNING_KEYS[%d] must be at least %d bytes", i, minFormalSigningKeyBytes)
		}
	}
	if c.IdentityDirURL != "" {
		if _, err := governance.NewHTTPIdentityDirectory(governance.HTTPDirectoryConfig{
			BaseURL:           c.IdentityDirURL,
			BearerToken:       c.IdentityDirToken,
			AllowInsecureHTTP: c.IdentityDirAllowInsecureHTTP,
		}); err != nil {
			return fmt.Errorf("invalid COGNARA_IDENTITY_DIR_URL: %w", err)
		}
	}
	if c.SSOLoginURL != "" {
		ssoURL, err := url.Parse(c.SSOLoginURL)
		if err != nil || ssoURL == nil || (ssoURL.Scheme != "http" && ssoURL.Scheme != "https") || ssoURL.Host == "" {
			return errors.New("COGNARA_SSO_LOGIN_URL must be a valid http(s) URL")
		}
	}
	return nil
}

func openFormalStore(cfg FormalPlatformConfig) (*app.Store, error) {
	switch cfg.StoreDriver {
	case "json":
		return app.Open(cfg.StorePath)
	case "sqlite":
		return app.OpenSQLite(cfg.StorePath)
	case "mysql":
		return app.OpenMySQL(cfg.MySQLDSN)
	case "postgres":
		return app.OpenPostgres(cfg.PostgresDSN)
	default:
		return nil, fmt.Errorf("unsupported COGNARA_STORE_DRIVER %q", cfg.StoreDriver)
	}
}

// RefuseWeKnoraHostFormalMixing returns an error when COGNARA_FORMAL_ENABLED
// asks the WeKnora cmd/server dig host to own Cognara. Production F/G must run
// as cmd/cognara-server.
func RefuseWeKnoraHostFormalMixing() error {
	cfg, err := FormalPlatformConfigFromEnv()
	if err != nil {
		return err
	}
	if cfg.Enabled {
		return errors.New(
			"COGNARA_FORMAL_ENABLED=true is not supported on WeKnora cmd/server; " +
				"run cmd/cognara-server as the Cognara production process",
		)
	}
	return nil
}

// RegisterFormalPlatformFromEnv is retained for package tests of the retired
// dig mixing path. Production cmd/server must call RefuseWeKnoraHostFormalMixing
// instead of registering Cognara into the WeKnora container.
func RegisterFormalPlatformFromEnv(container *dig.Container) error {
	cfg, err := FormalPlatformConfigFromEnv()
	if err != nil {
		return err
	}
	return RegisterFormalPlatform(container, cfg)
}

// RegisterFormalPlatform provides *host.ApplicationSessions into a dig container.
// Production deployments must not use this path; prefer BuildStandaloneFormalServer.
func RegisterFormalPlatform(container *dig.Container, cfg FormalPlatformConfig) error {
	if !cfg.Enabled {
		return nil
	}
	if err := cfg.Validate(); err != nil {
		return err
	}
	type provideParams struct {
		dig.In
		MCP           interfaces.MCPServiceService      `optional:"true"`
		MCPPolicies   interfaces.MCPToolApprovalService `optional:"true"`
		Models        interfaces.ModelService           `optional:"true"`
		Auth          interfaces.UserService            `optional:"true"`
		Cleaner       interfaces.ResourceCleaner        `optional:"true"`
		TenantMembers interfaces.TenantMemberRepository `optional:"true"`
		Users         interfaces.UserRepository         `optional:"true"`
	}
	return container.Provide(func(params provideParams) (*host.ApplicationSessions, error) {
		var tools *hostMCP
		if params.MCP != nil && params.MCPPolicies != nil {
			tools = &hostMCP{services: params.MCP, policies: params.MCPPolicies, connect: mcpClientForService}
		}
		directory, err := resolveFormalIdentityDirectory(cfg, params.TenantMembers, params.Users)
		if err != nil {
			return nil, err
		}
		sessions, cleanup, err := buildFormalPlatformRuntimeWithAuth(
			cfg, params.Auth, params.Models, tools, directory,
		)
		if err != nil {
			return nil, err
		}
		if params.Cleaner != nil {
			params.Cleaner.RegisterWithName("cognara-formal-platform", cleanup)
		}
		return sessions, nil
	})
}

func resolveFormalIdentityDirectory(
	cfg FormalPlatformConfig,
	members interfaces.TenantMemberRepository,
	users interfaces.UserRepository,
) (governance.IdentityDirectory, error) {
	if cfg.IdentityDirURL != "" {
		return governance.NewHTTPIdentityDirectory(governance.HTTPDirectoryConfig{
			BaseURL:           cfg.IdentityDirURL,
			BearerToken:       cfg.IdentityDirToken,
			AllowInsecureHTTP: cfg.IdentityDirAllowInsecureHTTP,
		})
	}
	if members != nil && users != nil {
		return NewHostIdentityDirectory(members, users, cfg.DefaultScope)
	}
	return nil, nil
}

// BuildStandaloneFormalServer constructs the production Cognara F/G runtime
// without WeKnora dig, Session dispatch, or demo identities. AuthKit is mandatory.
func BuildStandaloneFormalServer(cfg FormalPlatformConfig) (*Server, types.CleanupFunc, error) {
	if !cfg.Enabled {
		return nil, nil, errors.New("standalone cognara-server requires COGNARA_FORMAL_ENABLED=true")
	}
	if err := cfg.Validate(); err != nil {
		return nil, nil, err
	}
	cfg.allowHostIdentityForTests = false
	directory, err := resolveFormalIdentityDirectory(cfg, nil, nil)
	if err != nil {
		return nil, nil, err
	}
	server, cleanup, err := buildFormalServer(cfg, nil, nil, nil, directory)
	if err != nil {
		return nil, nil, err
	}
	if server.AuthKit == nil {
		_ = cleanup()
		return nil, nil, errors.New(
			"standalone AuthKit is required for cognara-server; set COGNARA_AUTHKIT_ENABLED=true",
		)
	}
	return server, cleanup, nil
}

func buildFormalPlatformRuntime(cfg FormalPlatformConfig) (*host.ApplicationSessions, types.CleanupFunc, error) {
	directory, err := resolveFormalIdentityDirectory(cfg, nil, nil)
	if err != nil {
		return nil, nil, err
	}
	return buildFormalPlatformRuntimeWithAuth(cfg, nil, nil, nil, directory)
}

func buildFormalPlatformRuntimeWithAuth(
	cfg FormalPlatformConfig,
	auth interfaces.UserService,
	hostModels interfaces.ModelService,
	tools *hostMCP,
	directory governance.IdentityDirectory,
) (*host.ApplicationSessions, types.CleanupFunc, error) {
	server, cleanup, err := buildFormalServer(cfg, auth, hostModels, tools, directory)
	if err != nil {
		return nil, nil, err
	}
	handler, err := server.FormalSessionHandler()
	if err != nil {
		_ = cleanup()
		return nil, nil, err
	}
	return &host.ApplicationSessions{
		Handler:        handler,
		AuthKitEnabled: server.AuthKit != nil,
	}, cleanup, nil
}

func buildFormalServer(
	cfg FormalPlatformConfig,
	auth interfaces.UserService,
	hostModels interfaces.ModelService,
	tools *hostMCP,
	directory governance.IdentityDirectory,
) (*Server, types.CleanupFunc, error) {
	store, err := openFormalStore(cfg)
	if err != nil {
		return nil, nil, fmt.Errorf("open formal cognara store: %w", err)
	}
	models, err := agentruntime.Load(cfg.ModelConfigPath)
	if err != nil {
		_ = store.Close()
		return nil, nil, fmt.Errorf("load formal cognara model config: %w", err)
	}
	client := &cognitive.Client{
		BaseURL:      cfg.CognitiveURL,
		ServiceToken: cfg.ServiceToken,
		SigningKey:   cfg.SigningKey,
	}
	authKitConfig, err := authkit.ConfigFromEnv(os.Getenv)
	if err != nil {
		_ = store.Close()
		return nil, nil, fmt.Errorf("configure standalone authkit: %w", err)
	}
	authKit, err := authkit.New(context.Background(), authKitConfig)
	if err != nil {
		_ = store.Close()
		return nil, nil, fmt.Errorf("initialize standalone authkit: %w", err)
	}
	if authKit == nil && !cfg.allowHostIdentityForTests {
		_ = store.Close()
		return nil, nil, errors.New(
			"standalone AuthKit is required when COGNARA_FORMAL_ENABLED=true; set COGNARA_AUTHKIT_ENABLED=true",
		)
	}
	providerName := ""
	if authKit != nil {
		providerName = authKit.ProviderName()
	} else {
		providerName = strings.TrimSpace(cfg.AuthProviderName)
	}
	if providerName == "" {
		if named, ok := directory.(interface{ SourceName() string }); ok && strings.TrimSpace(named.SourceName()) != "" {
			providerName = named.SourceName()
		} else if cfg.IdentityDirURL != "" {
			providerName = "企业共享身份目录"
		} else {
			providerName = "WeKnora 企业账号"
		}
	}
	revocations, revErr := openFormalRevocationChecker(context.Background(), store)
	if revErr != nil {
		_ = store.Close()
		return nil, nil, revErr
	}
	identityResolver := HostBrowserIdentityResolver(cfg.DefaultScope)
	authLoginURL := cfg.SSOLoginURL
	var hostAuth interfaces.UserService = auth
	identityDirectory := directory
	if authKit != nil {
		identityResolver = AuthKitIdentityResolver(authKit)
		authLoginURL = authKit.LoginURL()
		hostAuth = nil
		identityDirectory = AuthKitIdentityDirectory(authKit)
	}
	server := &Server{
		AllowDemoIdentities:    false,
		ResolveBrowserIdentity: identityResolver,
		AuthKit:                authKit,
		HostAuth:               hostAuth,
		hostMCP:                tools,
		IdentityDirectory:      identityDirectory,
		RevocationChecker:      revocations,
		AuthProviderName:       providerName,
		AuthLoginURL:           authLoginURL,
		Models:                 models,
		Store:                  store,
		Client:                 client,
		ServiceToken:           cfg.ServiceToken,
		SigningKey:             cfg.SigningKey,
		PreviousSigningKeys:    cfg.PreviousSigningKeys,
		PlatformURL:            cfg.PlatformURL,
		PeerDeliveryURL:        cfg.PeerDeliveryURL,
		CatalogMode:            cfg.CatalogMode,
		ABCBaseURL:             cfg.ABCBaseURL,
		CatalogSource:          ResolveCatalogSource(cfg.CatalogMode, cfg.CognitiveURL),
	}
	if _, err := server.FormalSessionHandler(); err != nil {
		_ = store.Close()
		return nil, nil, err
	}

	var internalServer *http.Server
	if cfg.InternalListenAddr != "" {
		listener, listenErr := net.Listen("tcp", cfg.InternalListenAddr)
		if listenErr != nil {
			_ = store.Close()
			return nil, nil, fmt.Errorf("listen formal cognara internal endpoint %s: %w", cfg.InternalListenAddr, listenErr)
		}
		internalServer = &http.Server{
			Addr:              listener.Addr().String(),
			Handler:           server.trace(server.InternalHandler()),
			ReadHeaderTimeout: 5 * time.Second,
		}
		go func() {
			if serveErr := internalServer.Serve(listener); serveErr != nil && !errors.Is(serveErr, http.ErrServerClosed) {
				_ = serveErr
			}
		}()
	}

	var stopWorker context.CancelFunc
	var workerDone <-chan struct{}
	if cfg.StartOutboxWorker {
		var workerCtx context.Context
		workerCtx, stopWorker = context.WithCancel(context.Background())
		workerDone = server.StartOutboxWorker(workerCtx, ParseOutboxFlushInterval())
	}

	cleanup := func() error {
		var errs []error
		if internalServer != nil {
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			defer cancel()
			if err := internalServer.Shutdown(ctx); err != nil {
				errs = append(errs, err)
			}
		}
		if stopWorker != nil {
			stopWorker()
			<-workerDone
		}
		if err := store.Close(); err != nil {
			errs = append(errs, err)
		}
		return errors.Join(errs...)
	}

	return server, cleanup, nil
}

func openFormalRevocationChecker(ctx context.Context, store *app.Store) (governance.RevocationChecker, error) {
	if db, dialect := store.SQLDB(); db != nil && dialect != "" {
		return governance.NewSQLRevocationStore(ctx, db, dialect)
	}
	return governance.NewRevocationList(), nil
}
