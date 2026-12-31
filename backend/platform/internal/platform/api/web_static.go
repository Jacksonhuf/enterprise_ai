package api

import (
	"net/http"
	"os"
	"path"
	"path/filepath"
	"strings"
)

// withOptionalWebDir serves the Cognara SPA from disk for non-API paths when
// WebDir is configured. API, AuthKit, health, and internal routes stay on the
// primary handler so pre-production can keep a single public port.
func (s *Server) withOptionalWebDir(api http.Handler) http.Handler {
	webDir := strings.TrimSpace(s.WebDir)
	if webDir == "" {
		return api
	}
	contentFS := http.Dir(webDir)
	fileServer := http.FileServer(contentFS)
	index := filepath.Join(webDir, "index.html")
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if shouldPassToAPI(r.URL.Path) {
			api.ServeHTTP(w, r)
			return
		}
		clean := path.Clean("/" + r.URL.Path)
		if clean != "/" {
			if file, err := contentFS.Open(clean); err == nil {
				info, statErr := file.Stat()
				_ = file.Close()
				// Directories are SPA routes: the /assets page shares its name with a build directory.
				if statErr == nil && !info.IsDir() {
					fileServer.ServeHTTP(w, r)
					return
				}
			}
		}
		http.ServeFile(w, r, index)
	})
}

func shouldPassToAPI(urlPath string) bool {
	p := path.Clean("/" + urlPath)
	switch {
	case p == "/health", p == "/ready":
		return true
	case strings.HasPrefix(p, "/api/"), strings.HasPrefix(p, "/internal/"):
		return true
	default:
		return false
	}
}

func webDirFromEnv() string {
	return strings.TrimSpace(os.Getenv("COGNARA_WEB_DIR"))
}
