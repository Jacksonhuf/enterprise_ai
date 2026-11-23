package applications

import (
	"context"
	"database/sql"
	_ "embed"
	"strings"
)

//go:embed migrations/008_outbox.sql
var mysqlOutboxDDL string

func createMySQLOutboxSchema(ctx context.Context, db *sql.DB) error {
	for _, statement := range strings.Split(mysqlOutboxDDL, ";") {
		if strings.TrimSpace(statement) == "" {
			continue
		}
		if _, err := db.ExecContext(ctx, statement); err != nil {
			return err
		}
	}
	return nil
}

func outboxSchemaSpecs() map[string]applicationSchemaSpec {
	cols := map[string]string{
		"outbox_id": "varbinary(512)", "tenant_id": "varbinary(64)", "ordinal": "bigint unsigned",
		"kind": "varbinary(64)", "target_path": "varbinary(512)", "ref_event_id": "varbinary(512)",
		"status": "varbinary(32)", "attempts": "int unsigned", "next_attempt_at": "varbinary(64)",
		"created_at": "varbinary(64)", "metadata": "json", "raw_payload": "longblob",
	}
	return map[string]applicationSchemaSpec{
		"cognara_fg_outbox": {
			columns: cols,
			indexes: schemaIndexes(
				map[string][]string{
					"PRIMARY": {"outbox_id"},
				},
				map[string][]string{
					"outbox_tenant_status": {"tenant_id", "status", "ordinal"},
					"outbox_ref_event":     {"ref_event_id"},
				},
			),
			checks: map[string]string{
				"outbox_metadata_object": "json_type(metadata)='OBJECT'",
			},
		},
	}
}

func validateMySQLOutboxSchema(ctx context.Context, q applicationSchemaQuery) error {
	for table, spec := range outboxSchemaSpecs() {
		if err := validateApplicationTable(ctx, q, table, spec); err != nil {
			return err
		}
	}
	return nil
}