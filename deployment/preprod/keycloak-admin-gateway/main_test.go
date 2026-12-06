package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"testing"
)

func TestAdminPathsAreBlocked(t *testing.T) {
	for _, candidate := range []string{
		"/admin",
		"/admin/",
		"/admin/master/console/",
		"/ADMIN/master/console/",
		"//admin/master/console/",
		"/%61dmin/master/console/",
	} {
		if !isBlockedAdminPath(candidate) {
			t.Errorf("expected %q to be blocked", candidate)
		}
	}
	for _, candidate := range []string{
		"/",
		"/realms/cognara/.well-known/openid-configuration",
		"/resources/main.css",
		"/administrator",
	} {
		if isBlockedAdminPath(candidate) {
			t.Errorf("expected %q to pass", candidate)
		}
	}
}

func TestGatewayBlocksAdminAndProxiesRealmRoutes(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, request *http.Request) {
		w.Header().Set("X-Upstream-Path", request.URL.Path)
		_, _ = io.WriteString(w, "upstream")
	}))
	defer upstream.Close()
	target, err := url.Parse(upstream.URL)
	if err != nil {
		t.Fatal(err)
	}
	gateway := httptest.NewServer(newGatewayHandler(target))
	defer gateway.Close()

	adminRequest, err := http.Get(gateway.URL + "/admin/master/console/")
	if err != nil {
		t.Fatal(err)
	}
	_ = adminRequest.Body.Close()
	if adminRequest.StatusCode != http.StatusNotFound {
		t.Fatalf("admin status=%d, want 404", adminRequest.StatusCode)
	}

	realmRequest, err := http.Get(gateway.URL + "/realms/cognara/.well-known/openid-configuration")
	if err != nil {
		t.Fatal(err)
	}
	_ = realmRequest.Body.Close()
	if realmRequest.StatusCode != http.StatusOK ||
		realmRequest.Header.Get("X-Upstream-Path") != "/realms/cognara/.well-known/openid-configuration" {
		t.Fatalf("realm proxy status=%d path=%q", realmRequest.StatusCode, realmRequest.Header.Get("X-Upstream-Path"))
	}
}
