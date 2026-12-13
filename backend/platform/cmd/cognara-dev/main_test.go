package main

import (
	"bytes"
	"context"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"
)

func TestDevHostProcessHelper(t *testing.T) {
	if os.Getenv("COGNARA_TEST_DEV_HOST_CHILD") != "1" {
		t.Skip("owned subprocess only")
	}
	for i, arg := range os.Args {
		if arg == "--" {
			os.Args = append([]string{"cognara-dev"}, os.Args[i+1:]...)
			main()
			return
		}
	}
	t.Fatal("missing helper arguments")
}

func devHostCommand(t *testing.T, args ...string) *exec.Cmd {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	t.Cleanup(cancel)
	cmd := exec.CommandContext(ctx, os.Args[0], append([]string{"-test.run=^TestDevHostProcessHelper$", "--"}, args...)...)
	cmd.Env = append(os.Environ(), "COGNARA_TEST_DEV_HOST_CHILD=1", "COGNARA_PLATFORM_URL=", "COGNARA_OUTBOX_FLUSH_INTERVAL_SEC=0", "FG_CATALOG_MODE=bridge", "ABC_BASE_URL=")
	return cmd
}

func TestDevHostRejectsImplicitDemoBeforeCreatingStore(t *testing.T) {
	data := filepath.Join(t.TempDir(), "not-created", "state.json")
	cmd := devHostCommand(t, "--data", data)
	out, err := cmd.CombinedOutput()
	if err == nil || !strings.Contains(string(out), "Pass --demo") {
		t.Fatalf("implicit demo not rejected: %v %s", err, out)
	}
	if _, err := os.Stat(filepath.Dir(data)); !os.IsNotExist(err) {
		t.Fatal("implicit demo initialized persistence")
	}
}

func TestDevHostExplicitDemoEnablesBrowserIdentityAndGracefulShutdown(t *testing.T) {
	a, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	b, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		a.Close()
		t.Fatal(err)
	}
	port, mockPort := a.Addr().(*net.TCPAddr).Port, b.Addr().(*net.TCPAddr).Port
	a.Close()
	b.Close()
	cmd := devHostCommand(t, "--demo", "--port", fmt.Sprint(port), "--mock-port", fmt.Sprint(mockPort), "--data", filepath.Join(t.TempDir(), "state.json"))
	cmd.Env = append(cmd.Env, "COGNARA_SERVICE_TOKEN=dev-host-shared-token")
	var logs bytes.Buffer
	cmd.Stdout, cmd.Stderr = &logs, &logs
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	waited := false
	t.Cleanup(func() {
		if !waited {
			cmd.Process.Kill()
			cmd.Wait()
		}
		if t.Failed() {
			t.Log(logs.String())
		}
	})
	client := &http.Client{Timeout: 200 * time.Millisecond}
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		r, _ := http.NewRequest("GET", fmt.Sprintf("http://127.0.0.1:%d/api/v1/cognitive/me", port), nil)
		r.Header.Set("Authorization", "Bearer demo-user")
		resp, err := client.Do(r)
		if err == nil {
			resp.Body.Close()
			if resp.StatusCode != 200 {
				t.Fatalf("explicit --demo failed: status=%d", resp.StatusCode)
			}
			svcReq, _ := http.NewRequest("GET", fmt.Sprintf("http://127.0.0.1:%d/internal/v1/outbox-metrics", port), nil)
			svcReq.Header.Set("Authorization", "Bearer dev-host-shared-token")
			svcResp, svcErr := client.Do(svcReq)
			if svcErr != nil {
				t.Fatalf("internal outbox-metrics request failed: %v", svcErr)
			}
			svcResp.Body.Close()
			if svcResp.StatusCode != 200 {
				t.Fatalf("COGNARA_SERVICE_TOKEN was not honored in local mock mode: status=%d", svcResp.StatusCode)
			}
			if err := cmd.Process.Signal(syscall.SIGTERM); err != nil {
				t.Fatal(err)
			}
			err := cmd.Wait()
			waited = true
			if err != nil {
				t.Fatalf("graceful shutdown failed: %v", err)
			}
			return
		}
		time.Sleep(25 * time.Millisecond)
	}
	t.Fatal("explicit demo host did not become available")
}

func TestDevelopmentSigningKey(t *testing.T) {
	const external = "http://127.0.0.1:8034"
	configured := strings.Repeat("x", 32)
	if key, err := developmentSigningKey(external, configured); err != nil || string(key) != configured {
		t.Fatal("external development services must share their explicitly configured signing key")
	}
	if _, err := developmentSigningKey(external, "too short"); err == nil {
		t.Fatal("weak configured key must not be accepted")
	}
	for _, tc := range [][2]string{{external, ""}, {"", configured}} {
		first, err := developmentSigningKey(tc[0], tc[1])
		if err != nil {
			t.Fatal(err)
		}
		second, err := developmentSigningKey(tc[0], tc[1])
		if err != nil {
			t.Fatal(err)
		}
		if len(first) != 32 || bytes.Equal(first, second) || string(first) == configured {
			t.Fatal("unconfigured or fixture-only development servers must use a per-process key")
		}
	}
}

func TestValidCognitiveTimeout(t *testing.T) {
	for _, tc := range []struct {
		timeout time.Duration
		valid   bool
	}{
		{time.Second, true},
		{75 * time.Second, true},
		{2 * time.Minute, true},
		{time.Second - 1, false},
		{2*time.Minute + 1, false},
	} {
		if got := validCognitiveTimeout(tc.timeout); got != tc.valid {
			t.Fatalf("validCognitiveTimeout(%s)=%v want %v", tc.timeout, got, tc.valid)
		}
	}
}
