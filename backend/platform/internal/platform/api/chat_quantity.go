package api

import (
	"regexp"
	"strconv"
	"strings"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

var explicitReplenishmentTarget = regexp.MustCompile(`目标数量\s*(?:是|为|[:：=])?\s*([+-]?[0-9]+(?:\.[0-9]+)?)(?:[，。；、,;！!？?\s]|$)`)

// Reject only an explicitly invalid target for the published replenishment
// contract. Discovery, interpretation and tool selection remain with the model.
func invalidExplicitReplenishmentQuantity(query string, release app.Release) bool {
	if !orderPattern.MatchString(query) || (!strings.Contains(query, "缺口") && !strings.Contains(query, "补货")) {
		return false
	}
	matches := explicitReplenishmentTarget.FindAllStringSubmatch(query, -1)
	if len(matches) != 1 {
		return false
	}
	for _, ref := range release.Config.CapabilityRefs.ServiceRefs {
		if ref.ServiceID == "replenishment-gap" && ref.Version == "v1.1" {
			n, err := strconv.Atoi(matches[0][1])
			return err != nil || n < 1 || n > 100000
		}
	}
	return false
}
