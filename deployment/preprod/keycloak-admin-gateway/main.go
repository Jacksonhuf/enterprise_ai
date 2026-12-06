package main

import (
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"path"
	"strings"
	"time"
)

func isBlockedAdminPath(rawPath string) bool {
	decoded, err := url.PathUnescape(rawPath)
	if err != nil {
		return true
	}
	cleaned := strings.ToLower(path.Clean("/" + strings.TrimPrefix(decoded, "/")))
	return cleaned == "/admin" || strings.HasPrefix(cleaned, "/admin/")
}

func newGatewayHandler(upstream *url.URL) http.Handler {
	proxy := httputil.NewSingleHostReverseProxy(upstream)
	originalDirector := proxy.Director
	proxy.Director = func(request *http.Request) {
		originalDirector(request)
		request.Host = originalHost(request)
	}
	return http.HandlerFunc(func(w http.ResponseWriter, request *http.Request) {
		if isBlockedAdminPath(request.URL.EscapedPath()) {
			http.NotFound(w, request)
			return
		}
		proxy.ServeHTTP(w, request)
	})
}

func originalHost(request *http.Request) string {
	if forwarded := strings.TrimSpace(request.Header.Get("X-Forwarded-Host")); forwarded != "" {
		return forwarded
	}
	return request.Host
}

func main() {
	listen := strings.TrimSpace(os.Getenv("GATEWAY_LISTEN"))
	if listen == "" {
		listen = "127.0.0.1:8085"
	}
	upstreamRaw := strings.TrimSpace(os.Getenv("GATEWAY_UPSTREAM"))
	if upstreamRaw == "" {
		upstreamRaw = "http://127.0.0.1:18085"
	}
	upstream, err := url.Parse(upstreamRaw)
	if err != nil || upstream.Scheme != "http" || upstream.Host == "" {
		log.Fatalf("invalid GATEWAY_UPSTREAM %q", upstreamRaw)
	}
	server := &http.Server{
		Addr:              listen,
		Handler:           newGatewayHandler(upstream),
		ReadHeaderTimeout: 10 * time.Second,
		IdleTimeout:       90 * time.Second,
	}
	log.Printf("Keycloak admin gateway listening on %s; upstream %s; /admin blocked", listen, upstreamRaw)
	if err := server.ListenAndServe(); err != nil && err != http.ErrServerClosed {
		log.Fatal(err)
	}
}
