package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/base64"
	"fmt"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestCognaraServerProcessHelper(t *testing.T) {
	if os.Getenv("COGNARA_TEST_SERVER_CHILD") != "1" {
		t.Skip("owned subprocess only")
	}
	for i, arg := range os.Args {
		if arg == "--" {
			os.Args = append([]string{"cognara-server"}, os.Args[i+1:]...)
			main()
			return
		}
	}
	t.Fatal("missing helper arguments")
}

func serverCommand(t *testing.T, env []string) *exec.Cmd {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=^TestCognaraServerProcessHelper$", "--")
	cmd.Env = append(append([]string{}, os.Environ()...), "COGNARA_TEST_SERVER_CHILD=1")
	cmd.Env = append(cmd.Env, env...)
	return cmd
}

func TestCognaraServerRejectsMissingFormalFlag(t *testing.T) {
	cmd := serverCommand(t, []string{"COGNARA_FORMAL_ENABLED="})
	out, err := cmd.CombinedOutput()
	if err == nil || !strings.Contains(string(out), "COGNARA_FORMAL_ENABLED=true") {
		t.Fatalf("missing formal flag not rejected: %v %s", err, out)
	}
}

func TestCognaraServerRejectsMissingAuthKit(t *testing.T) {
	dir := t.TempDir()
	storePath := filepath.Join(dir, "state.sqlite")
	cmd := serverCommand(t, []string{
		"COGNARA_FORMAL_ENABLED=true",
		"COGNARA_STORE_DRIVER=sqlite",
		"COGNARA_STORE_PATH=" + storePath,
		"COGNARA_COGNITIVE_URL=http://127.0.0.1:18081",
		"COGNARA_SERVICE_TOKEN=formal-svc-token",
		"COGNARA_SIGNING_KEY=0123456789abcdef0123456789abcdef",
		"COGNARA_AUTHKIT_ENABLED=false",
		"COGNARA_LISTEN_ADDR=127.0.0.1:0",
	})
	out, err := cmd.CombinedOutput()
	if err == nil || !strings.Contains(string(out), "AuthKit") {
		t.Fatalf("missing AuthKit not rejected: %v %s", err, out)
	}
}

func TestCognaraServerStartsWithAuthKitAndServesHealth(t *testing.T) {
	idp := startTestOIDC(t)
	dir := t.TempDir()
	storePath := filepath.Join(dir, "state.sqlite")
	authStore := filepath.Join(dir, "authkit.json")
	migrateSQLiteRevocations(t, storePath)

	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	port := listener.Addr().(*net.TCPAddr).Port
	_ = listener.Close()

	jwtKey := base64.RawStdEncoding.EncodeToString([]byte("cognara-server-test-jwt-key-32bytes!!"))
	stateKey := base64.RawStdEncoding.EncodeToString([]byte("cognara-server-test-state-key-32byte"))
	cmd := serverCommand(t, []string{
		"COGNARA_FORMAL_ENABLED=true",
		"COGNARA_STORE_DRIVER=sqlite",
		"COGNARA_STORE_PATH=" + storePath,
		"COGNARA_COGNITIVE_URL=http://127.0.0.1:18081",
		"COGNARA_SERVICE_TOKEN=formal-svc-token",
		"COGNARA_SIGNING_KEY=0123456789abcdef0123456789abcdef",
		"COGNARA_LISTEN_ADDR=" + fmt.Sprintf("127.0.0.1:%d", port),
		"COGNARA_OUTBOX_DELIVERY=false",
		"COGNARA_AUTHKIT_ENABLED=true",
		"COGNARA_AUTHKIT_ISSUER_URL=" + idp.URL,
		"COGNARA_AUTHKIT_CLIENT_ID=client",
		"COGNARA_AUTHKIT_CLIENT_SECRET=secret",
		"COGNARA_AUTHKIT_REDIRECT_URL=http://127.0.0.1/api/v1/authkit/oidc/callback",
		"COGNARA_AUTHKIT_ALLOW_INSECURE_HTTP=true",
		"COGNARA_AUTHKIT_COOKIE_SECURE=false",
		"COGNARA_AUTHKIT_JWT_KEY=" + jwtKey,
		"COGNARA_AUTHKIT_STATE_KEY=" + stateKey,
		"COGNARA_AUTHKIT_STORE_PATH=" + authStore,
		"COGNARA_AUTHKIT_DEFAULT_TENANT_ID=42",
	})
	var logs bytes.Buffer
	cmd.Stdout, cmd.Stderr = &logs, &logs
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	waited := false
	t.Cleanup(func() {
		if !waited {
			_ = cmd.Process.Kill()
			_ = cmd.Wait()
		}
		if t.Failed() {
			t.Log(logs.String())
		}
	})

	client := &http.Client{Timeout: 200 * time.Millisecond}
	deadline := time.Now().Add(8 * time.Second)
	base := fmt.Sprintf("http://127.0.0.1:%d", port)
	for time.Now().Before(deadline) {
		resp, err := client.Get(base + "/health")
		if err == nil {
			resp.Body.Close()
			if resp.StatusCode != http.StatusOK {
				t.Fatalf("health status=%d", resp.StatusCode)
			}
			authResp, authErr := client.Get(base + "/api/v1/authkit/config")
			if authErr != nil {
				t.Fatalf("authkit config: %v", authErr)
			}
			authResp.Body.Close()
			if authResp.StatusCode != http.StatusOK {
				t.Fatalf("authkit config status=%d", authResp.StatusCode)
			}
			if err := cmd.Process.Signal(syscall.SIGTERM); err != nil {
				t.Fatal(err)
			}
			if err := cmd.Wait(); err != nil {
				t.Fatalf("graceful shutdown failed: %v\n%s", err, logs.String())
			}
			waited = true
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatalf("cognara-server did not become ready\n%s", logs.String())
}

func migrateSQLiteRevocations(t *testing.T, storePath string) {
	t.Helper()
	store, err := app.OpenSQLite(storePath)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()
	db, dialect := store.SQLDB()
	if err := governance.MigrateSQLRevocationSchema(context.Background(), db, dialect); err != nil {
		t.Fatalf("MigrateSQLRevocationSchema: %v", err)
	}
}

func startTestOIDC(t *testing.T) *httptest.Server {
	t.Helper()
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	var issuer string
	mux := http.NewServeMux()
	mux.HandleFunc("/.well-known/openid-configuration", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = fmt.Fprintf(w, `{"issuer":%q,"authorization_endpoint":%q,"token_endpoint":%q,"jwks_uri":%q,"response_types_supported":["code"],"subject_types_supported":["public"],"id_token_signing_alg_values_supported":["RS256"],"scopes_supported":["openid","profile","email"]}`,
			issuer, issuer+"/authorize", issuer+"/token", issuer+"/jwks")
	})
	mux.HandleFunc("/jwks", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = fmt.Fprintf(w, `{"keys":[{"kty":"RSA","kid":"test","use":"sig","alg":"RS256","n":%q,"e":%q}]}`,
			base64.RawURLEncoding.EncodeToString(key.N.Bytes()),
			base64.RawURLEncoding.EncodeToString(big.NewInt(int64(key.E)).Bytes()))
	})
	mux.HandleFunc("/token", func(w http.ResponseWriter, _ *http.Request) {
		http.Error(w, "unused", http.StatusBadRequest)
	})
	server := httptest.NewServer(mux)
	issuer = server.URL
	t.Cleanup(server.Close)
	return server
}
