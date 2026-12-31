package api

import (
	"os"
	"strings"
)

const catalogSourceABC = "ABC_A4"

func envABCBaseURL() string {
	return strings.TrimSpace(os.Getenv("ABC_BASE_URL"))
}

func (s *Server) abcBaseURL() string {
	if strings.TrimSpace(s.ABCBaseURL) != "" {
		return strings.TrimSpace(s.ABCBaseURL)
	}
	return envABCBaseURL()
}

// Deployment opt-ins for the v2 provider contracts. Both default to the v1 behavior.
func envContextV2() bool { return strings.TrimSpace(os.Getenv("COGNARA_A4_CONTEXT_VERSION")) == "2" }
func envQueryV2() bool {
	return strings.TrimSpace(os.Getenv("COGNARA_SEMANTIC_QUERY_VERSION")) == "2"
}

func (s *Server) effectiveCatalogSource() string {
	return catalogSourceABC
}
