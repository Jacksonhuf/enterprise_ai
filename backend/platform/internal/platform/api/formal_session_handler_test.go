package api

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"github.com/gin-gonic/gin"
	"go.uber.org/dig"

	"github.com/Tencent/WeKnora/internal/platform/adapters/host"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

func TestFormalSessionHandlerRequiresTrustedConfiguration(t *testing.T) {
	deny := func(*http.Request) (governance.Principal, error) {
		return governance.Principal{}, errors.New("no verified host principal")
	}
	for _, server := range []*Server{
		nil,
		{},
		{Store: &app.Store{}, Client: &cognitive.Client{}},
		{Store: &app.Store{}, Client: &cognitive.Client{}, ResolveBrowserIdentity: deny, AllowDemoIdentities: true},
	} {
		if handler, err := server.FormalSessionHandler(); handler != nil || err == nil {
			t.Fatal("incomplete or demo configuration was accepted")
		}
	}

	server := &Server{Store: &app.Store{}, Client: &cognitive.Client{}, ResolveBrowserIdentity: deny}
	container := dig.New()
	if err := RegisterFormalSessions(container, server); err != nil {
		t.Fatal(err)
	}
	request := httptest.NewRequest(http.MethodGet, "/api/v1/sessions/session_0123456789abcdef01234567", nil)
	request.Header.Set("Authorization", "Bearer demo-user")
	response := httptest.NewRecorder()
	if err := container.Invoke(func(sessions *host.ApplicationSessions) {
		sessions.Handler.ServeHTTP(response, request)
	}); err != nil {
		t.Fatal(err)
	}
	if response.Code != http.StatusUnauthorized {
		t.Fatalf("status = %d; want 401", response.Code)
	}
}

func TestFormalSessionHandlerLifecycle(t *testing.T) {
	store, err := app.Open(filepath.Join(t.TempDir(), "fg.json"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = store.Close() })

	type principalKey struct{}
	resolver := func(r *http.Request) (governance.Principal, error) {
		principal, ok := r.Context().Value(principalKey{}).(governance.Principal)
		if !ok {
			return principal, errors.New("missing host identity")
		}
		return principal, nil
	}
	server := &Server{Store: store, Client: &cognitive.Client{}, ResolveBrowserIdentity: resolver}
	container := dig.New()
	if err := RegisterFormalSessions(container, server); err != nil {
		t.Fatal(err)
	}
	router := gin.New()
	v1 := router.Group("/api/v1", func(c *gin.Context) {
		var userID string
		switch c.GetHeader("Authorization") {
		case "Bearer fixture-owner":
			userID = "host-owner"
		case "Bearer fixture-other":
			userID = "host-other"
		default:
			c.AbortWithStatus(http.StatusUnauthorized)
			return
		}
		principal := governance.Principal{TenantID: "42", UserID: userID, Role: "user", Scope: "east", Groups: []string{"all-users"}}
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), principalKey{}, principal))
	})
	native := func(c *gin.Context) { c.Status(http.StatusTeapot) }
	if err := container.Invoke(func(sessions *host.ApplicationSessions) {
		v1.POST("/cognitive/apps/:app_id/sessions", sessions.Serve)
		v1.GET("/sessions", sessions.DispatchList, native)
		v1.GET("/sessions/:id", sessions.Dispatch("id"), native)
		v1.PUT("/sessions/:id", sessions.Dispatch("id"), native)
		v1.GET("/messages/:session_id/load", sessions.Dispatch("session_id"), native)
	}); err != nil {
		t.Fatal(err)
	}
	hostServer := httptest.NewServer(router)
	t.Cleanup(hostServer.Close)
	request := func(method, path, user, body string, want int) []byte {
		t.Helper()
		req, err := http.NewRequest(method, hostServer.URL+path, strings.NewReader(body))
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set("Authorization", "Bearer "+user)
		req.Header.Set("Content-Type", "application/json")
		response, err := hostServer.Client().Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer response.Body.Close()
		data, err := io.ReadAll(response.Body)
		if err != nil || response.StatusCode != want {
			t.Fatalf("%s %s: status = %d, want %d; body = %s; read error = %v", method, path, response.StatusCode, want, data, err)
		}
		return data
	}
	const (
		owner = "fixture-owner"
		other = "fixture-other"
		list  = "/api/v1/sessions?app_id=channel-replenishment"
	)
	created := request("POST", "/api/v1/cognitive/apps/channel-replenishment/sessions", owner, `{"title":"Formal session"}`, 200)
	var session app.Session
	if err := json.Unmarshal(created, &session); err != nil || session.ID == "" || session.Revision == "" || session.OwnerID != "host-owner" {
		t.Fatalf("invalid created session: %s, %v", created, err)
	}
	path := "/api/v1/sessions/" + session.ID
	messagePath := "/api/v1/messages/" + session.ID + "/load"
	if body := request("GET", list, owner, "", 200); !strings.Contains(string(body), session.ID) {
		t.Fatalf("owner history missing session: %s", body)
	}
	if body := request("GET", list, other, "", 200); strings.Contains(string(body), session.ID) {
		t.Fatalf("another user saw the session: %s", body)
	}
	request("GET", "/api/v1/sessions", owner, "", 418)
	request("GET", path, "demo-user", "", 401)
	request("GET", path, other, "", 404)
	request("GET", messagePath, other, "", 404)
	request("GET", messagePath, owner, "", 200)
	rename, err := json.Marshal(map[string]string{"title": "Renamed formal session", "expected_revision": session.Revision})
	if err != nil {
		t.Fatal(err)
	}
	request("PUT", path, other, string(rename), 404)
	request("PUT", path, owner, string(rename), 200)
	request("PUT", path, owner, string(rename), 409)
	if body := request("GET", path+"?include_messages=false", owner, "", 200); !strings.Contains(string(body), "Renamed formal session") {
		t.Fatalf("detail missing renamed title: %s", body)
	}
}
