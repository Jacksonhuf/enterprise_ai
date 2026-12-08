package host

import (
	"net/http"
	"net/url"
	"regexp"

	"github.com/gin-gonic/gin"

	"github.com/Tencent/WeKnora/internal/errors"
)

// F/G issues app.ID("session") IDs. The native host issues UUIDs.
var cognitiveSessionID = regexp.MustCompile(`^session_[0-9a-f]{24}$`)

// IsCognitiveSessionID reports whether id matches the F/G generated
// application session ID format ("session_" + 24 lowercase hex chars).
func IsCognitiveSessionID(id string) bool {
	return cognitiveSessionID.MatchString(id)
}

// RequireNativeSession keeps application sessions out of the native message
// and knowledge-QA handlers using the ":session_id" route parameter.
func RequireNativeSession(c *gin.Context) {
	if IsCognitiveSessionID(c.Param("session_id")) {
		rejectApplicationSession(c)
	}
}

// RequireNativeSessionParam rejects F/G application session IDs on native-only
// session routes regardless of whether the route binds ":id" or ":session_id".
func RequireNativeSessionParam(param string) gin.HandlerFunc {
	return func(c *gin.Context) {
		if IsCognitiveSessionID(c.Param(param)) {
			rejectApplicationSession(c)
		}
	}
}

// ApplicationSessions holds the in-process F/G endpoint selected by the host.
// The endpoint must apply F/G identity resolution and per-session authorization.
type ApplicationSessions struct {
	Handler http.Handler
	// AuthKitEnabled tells the host router that the F/G endpoint owns
	// authentication for application routes. When false, those routes run
	// after host auth so F/G can consume the verified host principal.
	AuthKitEnabled bool
}

// Dispatch must run after the host's route access checks. An application
// response is final, including authorization failures and missing sessions.
func (a *ApplicationSessions) Dispatch(sessionParam string) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !cognitiveSessionID.MatchString(c.Param(sessionParam)) {
			return
		}
		a.Serve(c)
	}
}

// DispatchList selects F/G when the caller requests an application history.
func (a *ApplicationSessions) DispatchList(c *gin.Context) {
	query, err := url.ParseQuery(c.Request.URL.RawQuery)
	if err != nil {
		_ = c.Error(errors.NewBadRequestError("Invalid session list query"))
		c.Abort()
		return
	}
	if query.Has("app_id") {
		a.Serve(c)
	}
}

// Serve handles routes owned exclusively by F/G, after the host access checks.
func (a *ApplicationSessions) Serve(c *gin.Context) {
	if a == nil || a.Handler == nil {
		rejectApplicationSession(c)
		return
	}
	c.Abort()
	a.Handler.ServeHTTP(c.Writer, c.Request)
}

func rejectApplicationSession(c *gin.Context) {
	_ = c.Error(errors.NewServiceUnavailableError("Cognitive application session runtime is not configured"))
	c.Abort()
}
