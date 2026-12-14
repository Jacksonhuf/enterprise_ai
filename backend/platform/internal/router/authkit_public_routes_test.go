package router

import "testing"

func TestApplicationSessionRequests(t *testing.T) {
	tests := []struct {
		method          string
		path            string
		applicationList bool
		signedIn        bool
		authKitEnabled  bool
		want            bool
	}{
		{method: "GET", path: "/api/v1/cognitive/auth-mode", want: true},
		{method: "POST", path: "/api/v1/cognitive/auth-mode", authKitEnabled: true, want: true},
		{method: "POST", path: "/api/v1/cognitive/auth-mode", want: false},
		{method: "GET", path: "/api/v1/authkit/config", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/authkit/config", want: false},
		{method: "GET", path: "/api/v1/authkit/oidc/start", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/authkit/oidc/callback", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/authkit/session", authKitEnabled: true, want: true},
		{method: "POST", path: "/api/v1/authkit/refresh", authKitEnabled: true, want: true},
		{method: "POST", path: "/api/v1/authkit/logout", authKitEnabled: true, want: true},
		{method: "POST", path: "/api/v1/authkit/oidc/backchannel-logout", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/cognitive/apps", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/cognitive/apps", want: false},
		{method: "GET", path: "/api/v1/cognitive/me", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/cognitive/runtime-status", authKitEnabled: true, want: true},
		{method: "GET", path: "/api/v1/cognitive/runtime-status", want: false},
		{method: "GET", path: "/api/v1/sessions/session_0123456789abcdef01234567", signedIn: true, want: true},
		{method: "GET", path: "/api/v1/sessions/session_0123456789abcdef01234567", want: false},
		{method: "GET", path: "/api/v1/sessions/550e8400-e29b-41d4-a716-446655440000", signedIn: true, want: false},
		{method: "GET", path: "/api/v1/sessions", applicationList: true, signedIn: true, want: true},
		{method: "GET", path: "/api/v1/sessions", applicationList: true, want: false},
		{method: "GET", path: "/api/v1/messages/session_0123456789abcdef01234567/load", signedIn: true, want: true},
		{method: "POST", path: "/api/v1/agent-chat/session_0123456789abcdef01234567", signedIn: true, want: true},
		{method: "GET", path: "/api/v1/sessions/continue-stream/session_0123456789abcdef01234567", signedIn: true, want: true},
		{method: "GET", path: "/api/v1/authkit-other", authKitEnabled: true, want: false},
		{method: "GET", path: "/api/v1/cognitive-other", authKitEnabled: true, want: false},
	}
	for _, tt := range tests {
		if got := shouldServeApplicationSession(tt.method, tt.path, tt.applicationList, tt.signedIn, tt.authKitEnabled); got != tt.want {
			t.Errorf("shouldServeApplicationSession(%q, %q, %v, %v, %v) = %v, want %v", tt.method, tt.path, tt.applicationList, tt.signedIn, tt.authKitEnabled, got, tt.want)
		}
	}
}
