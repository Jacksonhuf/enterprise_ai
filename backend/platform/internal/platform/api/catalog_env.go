package api

import (
	"os"
	"strings"
)

func envCatalogMode() string {
	mode := strings.ToLower(strings.TrimSpace(os.Getenv("FG_CATALOG_MODE")))
	if mode == "" {
		// #411: target environments default to the A4 authority.
		// The D/E bridge is compatibility-only and must be opted into explicitly.
		return "abc"
	}
	return mode
}

func envABCBaseURL() string {
	return strings.TrimSpace(os.Getenv("ABC_BASE_URL"))
}

// ResolveCatalogSource labels the asset catalog authority for runtime-status and UI copy.
func ResolveCatalogSource(mode, cognitiveURL string) string {
	switch strings.ToLower(strings.TrimSpace(mode)) {
	case "abc":
		return "ABC_A4"
	default:
		if strings.TrimSpace(cognitiveURL) == "" {
			return "FG_VALIDATION"
		}
		return "DE_BRIDGE"
	}
}

func (s *Server) catalogMode() string {
	if strings.TrimSpace(s.CatalogMode) != "" {
		return strings.ToLower(strings.TrimSpace(s.CatalogMode))
	}
	return envCatalogMode()
}

func (s *Server) abcBaseURL() string {
	if strings.TrimSpace(s.ABCBaseURL) != "" {
		return strings.TrimSpace(s.ABCBaseURL)
	}
	return envABCBaseURL()
}

func (s *Server) effectiveCatalogSource() string {
	if strings.TrimSpace(s.CatalogSource) != "" {
		return s.CatalogSource
	}
	url := ""
	if s.Client != nil {
		url = s.Client.BaseURL
	}
	return ResolveCatalogSource(s.catalogMode(), url)
}

// catalogCompatibility marks a non-target catalog authority.
func catalogCompatibility(source string) bool {
	return source == "DE_BRIDGE" || source == "FG_VALIDATION"
}

// deCatalogSource is the label when asset rows come from D/E discover.
func (s *Server) deCatalogSource() string {
	url := ""
	if s.Client != nil {
		url = s.Client.BaseURL
	}
	return ResolveCatalogSource("bridge", url)
}