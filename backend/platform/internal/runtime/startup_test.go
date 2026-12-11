package runtime

import (
	"net/http"
	"testing"

	"github.com/gin-gonic/gin"
)

func TestGinRouteCountUsesCompletedRouterInReleaseMode(t *testing.T) {
	previousMode := gin.Mode()
	gin.SetMode(gin.ReleaseMode)
	t.Cleanup(func() {
		gin.SetMode(previousMode)
	})

	engine := gin.New()
	engine.GET("/health", func(*gin.Context) {})
	engine.GET("/api/v1/sessions", func(*gin.Context) {})
	engine.POST("/api/v1/sessions", func(*gin.Context) {})

	if got := ginRouteCount(engine); got != 3 {
		t.Fatalf("ginRouteCount() = %d, want 3", got)
	}
	if got := ginRouteCount(nil); got != 0 {
		t.Fatalf("ginRouteCount(nil) = %d, want 0", got)
	}
	if !engineHasRoute(engine, http.MethodPost, "/api/v1/sessions") {
		t.Fatal("expected POST /api/v1/sessions in completed route table")
	}
}

func engineHasRoute(engine *gin.Engine, method string, path string) bool {
	for _, route := range engine.Routes() {
		if route.Method == method && route.Path == path {
			return true
		}
	}
	return false
}
