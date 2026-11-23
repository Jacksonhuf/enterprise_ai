package applications

import (
	"context"
	"errors"
)

// PrepareSchema9IntegrationDB upgrades the validation fixture through schema 9 (outbox relational split).
func PrepareSchema9IntegrationDB(ctx context.Context, dsn string) error {
	if err := PrepareSchema8IntegrationDB(ctx, dsn); err != nil {
		return err
	}
	plan, err := PlanMySQLOutbox(ctx, dsn)
	if err != nil {
		return err
	}
	if !plan.ApplySupported || plan.SourceSchemaVersion != 8 {
		return errors.New("outbox plan not ready for schema9 apply")
	}
	_, err = ApplyMySQLOutbox(ctx, dsn, plan.SourceSHA256)
	return err
}