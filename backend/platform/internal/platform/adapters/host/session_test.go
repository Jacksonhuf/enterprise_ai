package host

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/gin-gonic/gin"

	"github.com/Tencent/WeKnora/internal/errors"
)

const (
	nativeSession      = "8ae32aa3-f63a-46bb-8bca-50d7efc073e2"
	applicationSession = "session_0123456789abcdef01234567"
)

func TestRequireNativeSession(t *testing.T) {
	for _, tc := range []struct {
		name, id string
		want     int
	}{
		{"native UUID", nativeSession, http.StatusNoContent},
		{"legacy native identifier", "session_legacy", http.StatusNoContent},
		{"generated application identifier", applicationSession, http.StatusServiceUnavailable},
	} {
		t.Run(tc.name, func(t *testing.T) {
			router := gin.New()
			router.Use(func(c *gin.Context) {
				c.Next()
				if last := c.Errors.Last(); last != nil {
					appErr, ok := errors.IsAppError(last.Err)
					if !ok || appErr.Code != errors.ErrServiceUnavailable {
						t.Fatalf("unexpected route error: %v", last.Err)
					}
					c.Status(appErr.HTTPCode)
				}
			})
			nativeCalls := 0
			router.POST("/agent-chat/:session_id", RequireNativeSession, func(c *gin.Context) {
				nativeCalls++
				c.Status(http.StatusNoContent)
			})
			response := httptest.NewRecorder()
			router.ServeHTTP(response, httptest.NewRequest(http.MethodPost, "/agent-chat/"+tc.id, nil))
			if response.Code != tc.want || (response.Code == http.StatusNoContent) != (nativeCalls == 1) {
				t.Fatalf("status = %d, native calls = %d; want status %d", response.Code, nativeCalls, tc.want)
			}
		})
	}
}

func TestApplicationSessionDispatch(t *testing.T) {
	type identityKey struct{}
	for _, tc := range []struct {
		name, method, route, param, sessionID string
		authorized, configured                bool
		applicationStatus, wantStatus         int
		wantApplication                       bool
	}{
		{"agent chat streams", "POST", "/agent-chat/:session_id", "session_id", applicationSession, true, true, 200, 200, true},
		{"message access denial is final", "GET", "/messages/:session_id/load", "session_id", applicationSession, true, true, 403, 403, true},
		{"stop response is final", "POST", "/sessions/:session_id/stop", "session_id", applicationSession, true, true, 409, 409, true},
		{"continuation streams", "GET", "/sessions/continue-stream/:session_id", "session_id", applicationSession, true, true, 200, 200, true},
		{"session detail missing is final", "GET", "/sessions/:id", "id", applicationSession, true, true, 404, 404, true},
		{"session rename", "PUT", "/sessions/:id", "id", applicationSession, true, true, 200, 200, true},
		{"native session", "GET", "/sessions/:id", "id", nativeSession, true, true, 500, 204, false},
		{"host denies before dispatch", "GET", "/sessions/:id", "id", applicationSession, false, true, 500, 401, false},
		{"runtime unavailable", "GET", "/sessions/:id", "id", applicationSession, true, false, 500, 503, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			path := strings.Replace(tc.route, ":"+tc.param, tc.sessionID, 1)
			applicationCalls, nativeCalls := 0, 0
			var sessions *ApplicationSessions
			if tc.configured {
				sessions = &ApplicationSessions{Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
					applicationCalls++
					if r.Context().Value(identityKey{}) != "host user" || r.Method != tc.method ||
						r.URL.Path != path || r.URL.Query().Get("probe") != "1" {
						t.Fatalf("host request was not preserved: %s %s", r.Method, r.URL)
					}
					body, err := io.ReadAll(r.Body)
					if err != nil || string(body) != "probe body" {
						t.Fatalf("request body = %q, err = %v", body, err)
					}
					w.Header().Set("Content-Type", "text/event-stream")
					w.WriteHeader(tc.applicationStatus)
					_, _ = io.WriteString(w, "data: probe\n\n")
					w.(http.Flusher).Flush()
				})}
			}
			router := gin.New()
			router.Handle(tc.method, tc.route, func(c *gin.Context) {
				c.Next()
				if last := c.Errors.Last(); last != nil {
					appErr, ok := errors.IsAppError(last.Err)
					if !ok || appErr.Code != errors.ErrServiceUnavailable {
						t.Fatalf("unexpected route error: %v", last.Err)
					}
					c.Status(appErr.HTTPCode)
				}
			}, func(c *gin.Context) {
				if !tc.authorized {
					c.AbortWithStatus(http.StatusUnauthorized)
					return
				}
				c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), identityKey{}, "host user"))
			}, sessions.Dispatch(tc.param), func(c *gin.Context) {
				nativeCalls++
				c.Status(http.StatusNoContent)
			})
			response := httptest.NewRecorder()
			router.ServeHTTP(response, httptest.NewRequest(tc.method, path+"?probe=1", strings.NewReader("probe body")))
			if response.Code != tc.wantStatus || (applicationCalls == 1) != tc.wantApplication ||
				(nativeCalls == 1) != (tc.wantStatus == http.StatusNoContent) {
				t.Fatalf("status = %d, app calls = %d, native calls = %d; want status %d", response.Code, applicationCalls, nativeCalls, tc.wantStatus)
			}
			if tc.wantApplication && (!response.Flushed || response.Body.String() != "data: probe\n\n" ||
				response.Header().Get("Content-Type") != "text/event-stream") {
				t.Fatalf("stream response was not forwarded: %q", response.Body.String())
			}
		})
	}
}

func TestApplicationOnlySessionRoute(t *testing.T) {
	for _, route := range []string{
		"/cognitive/apps/channel-replenishment/sessions",
		"/sessions/" + applicationSession + "/recover",
		"/sessions/" + applicationSession + "/tool-executions/lookup",
	} {
		t.Run(route, func(t *testing.T) {
			sessions := &ApplicationSessions{Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Method != http.MethodPost || r.URL.Path != route {
					t.Fatalf("request = %s %s", r.Method, r.URL.Path)
				}
				w.WriteHeader(http.StatusAccepted)
			})}
			router := gin.New()
			router.POST(route, sessions.Serve, func(c *gin.Context) {
				t.Fatal("unexpected handler after F/G dispatch")
			})
			response := httptest.NewRecorder()
			router.ServeHTTP(response, httptest.NewRequest(http.MethodPost, route, nil))
			if response.Code != http.StatusAccepted {
				t.Fatalf("status = %d; want 202", response.Code)
			}
		})
	}
}

func TestApplicationSessionList(t *testing.T) {
	for _, tc := range []struct {
		query string
		want  int
	}{
		{"limit=20", 204},
		{"app_id=channel-replenishment&cursor=next", 200},
		{"app_id=", 200},
		{"app_id=first&app_id=second", 200},
		{"app_id=%ZZ", 400},
	} {
		t.Run(tc.query, func(t *testing.T) {
			sessions := &ApplicationSessions{Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.URL.RawQuery != tc.query {
					t.Fatalf("query changed to %q", r.URL.RawQuery)
				}
				w.WriteHeader(http.StatusOK)
			})}
			router := gin.New()
			router.GET("/sessions", func(c *gin.Context) {
				c.Next()
				if last := c.Errors.Last(); last != nil {
					appErr, ok := errors.IsAppError(last.Err)
					if !ok {
						t.Fatalf("unexpected route error: %v", last.Err)
					}
					c.Status(appErr.HTTPCode)
				}
			}, sessions.DispatchList, func(c *gin.Context) {
				c.Status(http.StatusNoContent)
			})
			response := httptest.NewRecorder()
			router.ServeHTTP(response, httptest.NewRequest(http.MethodGet, "/sessions?"+tc.query, nil))
			if response.Code != tc.want {
				t.Fatalf("status = %d; want %d", response.Code, tc.want)
			}
		})
	}
}

func TestRequireNativeSessionParamBlocksCognitiveSessionsAcrossParams(t *testing.T) {
	gin.SetMode(gin.TestMode)
	router := gin.New()
	nativeReached := 0
	errorResponder := func(c *gin.Context) {
		c.Next()
		if last := c.Errors.Last(); last != nil {
			appErr, ok := errors.IsAppError(last.Err)
			if !ok {
				t.Fatalf("unexpected route error: %v", last.Err)
			}
			c.Status(appErr.HTTPCode)
		}
	}
	native := func(c *gin.Context) {
		nativeReached++
		c.Status(http.StatusNoContent)
	}
	v1 := router.Group("/api/v1", errorResponder)
	v1.DELETE("/sessions/:id", RequireNativeSessionParam("id"), native)
	v1.POST("/sessions/:session_id/fork", RequireNativeSessionParam("session_id"), native)
	v1.POST("/sessions/:session_id/rewind", RequireNativeSessionParam("session_id"), native)
	v1.DELETE("/messages/:session_id/:id", RequireNativeSession, native)

	cognitiveID := "session_0123456789abcdef01234567"
	nativeID := "11111111-2222-3333-4444-555555555555"
	if !IsCognitiveSessionID(cognitiveID) || IsCognitiveSessionID(nativeID) {
		t.Fatal("IsCognitiveSessionID misclassified test IDs")
	}

	for _, req := range []struct {
		method string
		path   string
		want   int
	}{
		{http.MethodDelete, "/api/v1/sessions/" + cognitiveID, http.StatusServiceUnavailable},
		{http.MethodPost, "/api/v1/sessions/" + cognitiveID + "/fork", http.StatusServiceUnavailable},
		{http.MethodPost, "/api/v1/sessions/" + cognitiveID + "/rewind", http.StatusServiceUnavailable},
		{http.MethodDelete, "/api/v1/messages/" + cognitiveID + "/msg-1", http.StatusServiceUnavailable},
	} {
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, httptest.NewRequest(req.method, req.path, nil))
		if rec.Code != req.want {
			t.Fatalf("%s %s: status = %d; want %d", req.method, req.path, rec.Code, req.want)
		}
	}
	if nativeReached != 0 {
		t.Fatalf("native handler reached %d times for cognitive session IDs; want 0", nativeReached)
	}

	for _, req := range []struct {
		method string
		path   string
	}{
		{http.MethodDelete, "/api/v1/sessions/" + nativeID},
		{http.MethodPost, "/api/v1/sessions/" + nativeID + "/fork"},
		{http.MethodPost, "/api/v1/sessions/" + nativeID + "/rewind"},
		{http.MethodDelete, "/api/v1/messages/" + nativeID + "/msg-1"},
	} {
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, httptest.NewRequest(req.method, req.path, nil))
		if rec.Code != http.StatusNoContent {
			t.Fatalf("%s %s: status = %d; want 204", req.method, req.path, rec.Code)
		}
	}
	if nativeReached != 4 {
		t.Fatalf("native handler reached %d times for native session IDs; want 4", nativeReached)
	}
}

func TestCognitiveWildcardServePreservesPathAndFailsClosedWhenNil(t *testing.T) {
	gin.SetMode(gin.TestMode)
	var seen []string
	configured := &ApplicationSessions{Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seen = append(seen, r.Method+" "+r.URL.Path)
		w.WriteHeader(http.StatusOK)
	})}

	buildRouter := func(sessions *ApplicationSessions) *gin.Engine {
		router := gin.New()
		group := router.Group("/api/v1/cognitive", func(c *gin.Context) {
			c.Next()
			if last := c.Errors.Last(); last != nil {
				if appErr, ok := errors.IsAppError(last.Err); ok {
					c.Status(appErr.HTTPCode)
				}
			}
		})
		for _, method := range []string{http.MethodGet, http.MethodPost, http.MethodPut, http.MethodDelete} {
			group.Handle(method, "/*path", sessions.Serve)
		}
		return router
	}

	okRouter := buildRouter(configured)
	nilRouter := buildRouter(nil)
	cases := []struct {
		method string
		path   string
	}{
		{http.MethodGet, "/api/v1/cognitive/me"},
		{http.MethodGet, "/api/v1/cognitive/apps"},
		{http.MethodPut, "/api/v1/cognitive/apps/channel-replenishment"},
		{http.MethodPost, "/api/v1/cognitive/apps/channel-replenishment/sessions"},
		{http.MethodDelete, "/api/v1/cognitive/governance/grants/g-1"},
	}
	for _, tc := range cases {
		rec := httptest.NewRecorder()
		okRouter.ServeHTTP(rec, httptest.NewRequest(tc.method, tc.path, nil))
		if rec.Code != http.StatusOK {
			t.Fatalf("configured %s %s: status = %d; want 200", tc.method, tc.path, rec.Code)
		}
		nilRec := httptest.NewRecorder()
		nilRouter.ServeHTTP(nilRec, httptest.NewRequest(tc.method, tc.path, nil))
		if nilRec.Code != http.StatusServiceUnavailable {
			t.Fatalf("unconfigured %s %s: status = %d; want 503", tc.method, tc.path, nilRec.Code)
		}
	}
	if len(seen) != len(cases) {
		t.Fatalf("forwarded %d requests; want %d", len(seen), len(cases))
	}
	for i, tc := range cases {
		want := tc.method + " " + tc.path
		if seen[i] != want {
			t.Fatalf("seen[%d] = %q; want %q", i, seen[i], want)
		}
	}
}
