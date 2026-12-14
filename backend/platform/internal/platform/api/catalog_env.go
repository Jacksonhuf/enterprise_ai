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

func (s *Server) effectiveCatalogSource() string {
	return catalogSourceABC
}
