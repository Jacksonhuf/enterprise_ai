package api

import (
	"crypto/hmac"
	"net/http"
	"strings"
)

// serviceAuthenticated is shared by internal admission and trusted tracing.
// Missing configuration never becomes a usable empty Bearer credential.
func (s *Server) serviceAuthenticated(r *http.Request) bool {
	values := r.Header.Values("Authorization")
	return strings.TrimSpace(s.ServiceToken) != "" && len(values) == 1 &&
		hmac.Equal([]byte(values[0]), []byte("Bearer "+s.ServiceToken))
}
