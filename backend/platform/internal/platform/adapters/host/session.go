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

// RequireNativeSession keeps application sessions out of the native message
// handlers until the formal host has a configured F/G runtime.
func RequireNativeSession(c *gin.Context) {
	if cognitiveSessionID.MatchString(c.Param("session_id")) {
		rejectApplicationSession(c)
	}
}

// ApplicationSessions holds the in-process F/G endpoint selected by the host.
// The endpoint must apply F/G identity resolution and per-session authorization.
type ApplicationSessions struct {
	Handler http.Handler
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
