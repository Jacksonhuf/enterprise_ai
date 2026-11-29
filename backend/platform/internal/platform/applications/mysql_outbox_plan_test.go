package applications

import (
	"context"
	"os"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func TestOutboxMigrationPlanOnSchema8(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema8IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	report, err := PlanMySQLOutbox(ctx, dsn)
	if err != nil || report.Status != "PLAN_VALIDATED" || report.SourceSchemaVersion != 8 || report.TargetSchemaVersion != 9 ||
		!report.RoundTripVerified || !report.ApplySupported {
		t.Fatal(report, err)
	}
	if _, err = PlanMySQLOutbox(ctx, dsn); err != nil {
		t.Fatal("outbox plan is not repeatable after rehearsal cleanup:", err)
	}
}
