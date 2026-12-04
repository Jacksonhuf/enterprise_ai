package governance

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
	"time"
)

const (
	revocationKindToken   = "token"
	revocationKindSubject = "subject"

	defaultSQLRevocationTimeout = 5 * time.Second
)

var requiredRevocationColumns = map[string]struct{}{
	"kind":               {},
	"tenant_id":          {},
	"revocation_key":     {},
	"cutoff_unix_ns":     {},
	"updated_at_unix_ns": {},
}

// PersistentTokenRevoker is an optional extension of TokenRevoker for durable,
// cross-instance revocation stores (SQLite/MySQL/PostgreSQL). Callers such as
// logout MUST fail closed when persistence returns an error instead of claiming
// revocation succeeded.
type PersistentTokenRevoker interface {
	RevokeTokenContext(ctx context.Context, jti string, expiresAt time.Time) error
	RevokeSubjectBeforeContext(ctx context.Context, tenantID, userID string, cutoff time.Time) error
}

// SQLRevocationStore persists per-token (jti) revocations and per-subject
// logout cutoffs in a shared SQL table (`cognara_fg_revocations`) across
// SQLite, MySQL, and PostgreSQL so multiple Go instances and restarts enforce
// identical revocation state.
type SQLRevocationStore struct {
	db      *sql.DB
	dialect string
	now     func() time.Time
}

func normalizeSQLRevocationDialect(dialect string) (string, error) {
	switch strings.ToLower(strings.TrimSpace(dialect)) {
	case "sqlite", "sqlite3":
		return "sqlite", nil
	case "mysql":
		return "mysql", nil
	case "postgres", "postgresql":
		return "postgres", nil
	default:
		return "", fmt.Errorf("unsupported sql revocation dialect: %q", dialect)
	}
}

// MigrateSQLRevocationSchema explicitly creates the `cognara_fg_revocations`
// table (idempotent) and validates its schema. Per repository rules, DDL MUST
// only be executed via an explicit migration command (`cognara-migrate-revocations`)
// and NEVER automatically during ordinary application startup.
func MigrateSQLRevocationSchema(ctx context.Context, db *sql.DB, dialect string) error {
	if db == nil {
		return errors.New("sql revocation migration requires a non-nil database handle")
	}
	normalized, err := normalizeSQLRevocationDialect(dialect)
	if err != nil {
		return err
	}
	var ddl string
	switch normalized {
	case "sqlite":
		ddl = `CREATE TABLE IF NOT EXISTS cognara_fg_revocations (
			kind TEXT NOT NULL,
			tenant_id TEXT NOT NULL,
			revocation_key TEXT NOT NULL,
			cutoff_unix_ns INTEGER NOT NULL,
			updated_at_unix_ns INTEGER NOT NULL,
			PRIMARY KEY (kind, tenant_id, revocation_key)
		)`
	case "mysql":
		ddl = `CREATE TABLE IF NOT EXISTS cognara_fg_revocations (
			kind VARCHAR(16) NOT NULL,
			tenant_id VARCHAR(128) NOT NULL,
			revocation_key VARCHAR(512) NOT NULL,
			cutoff_unix_ns BIGINT NOT NULL,
			updated_at_unix_ns BIGINT NOT NULL,
			PRIMARY KEY (kind, tenant_id, revocation_key)
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin`
	case "postgres":
		ddl = `CREATE TABLE IF NOT EXISTS cognara_fg_revocations (
			kind TEXT NOT NULL,
			tenant_id TEXT NOT NULL,
			revocation_key TEXT NOT NULL,
			cutoff_unix_ns BIGINT NOT NULL,
			updated_at_unix_ns BIGINT NOT NULL,
			PRIMARY KEY (kind, tenant_id, revocation_key)
		)`
	}

	opCtx, cancel := withRevocationTimeout(ctx)
	defer cancel()
	if _, err := db.ExecContext(opCtx, ddl); err != nil {
		return fmt.Errorf("migrate cognara_fg_revocations (%s): %w", normalized, err)
	}
	return ValidateSQLRevocationSchema(opCtx, db, normalized)
}

// ValidateSQLRevocationSchema performs a strictly read-only check that
// `cognara_fg_revocations` exists and exposes the expected columns (and InnoDB
// engine on MySQL). It never executes DDL.
func ValidateSQLRevocationSchema(ctx context.Context, db *sql.DB, dialect string) error {
	if db == nil {
		return errors.New("sql revocation schema check requires a non-nil database handle")
	}
	normalized, err := normalizeSQLRevocationDialect(dialect)
	if err != nil {
		return err
	}
	opCtx, cancel := withRevocationTimeout(ctx)
	defer cancel()

	found := map[string]bool{}
	switch normalized {
	case "sqlite":
		rows, err := db.QueryContext(opCtx, `SELECT name FROM pragma_table_info('cognara_fg_revocations')`)
		if err != nil {
			return fmt.Errorf("validate cognara_fg_revocations (sqlite): %w", err)
		}
		defer rows.Close()
		for rows.Next() {
			var col string
			if err := rows.Scan(&col); err != nil {
				return fmt.Errorf("scan cognara_fg_revocations column (sqlite): %w", err)
			}
			found[strings.ToLower(strings.TrimSpace(col))] = true
		}
		if err := rows.Err(); err != nil {
			return fmt.Errorf("validate cognara_fg_revocations (sqlite): %w", err)
		}
	case "mysql":
		var engine string
		err := db.QueryRowContext(opCtx, `SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='cognara_fg_revocations'`).Scan(&engine)
		if errors.Is(err, sql.ErrNoRows) {
			return errors.New("cognara_fg_revocations table missing; run cognara-migrate-revocations --apply explicitly")
		}
		if err != nil {
			return fmt.Errorf("validate cognara_fg_revocations table (mysql): %w", err)
		}
		if !strings.EqualFold(strings.TrimSpace(engine), "InnoDB") {
			return fmt.Errorf("cognara_fg_revocations requires InnoDB engine, got %q", engine)
		}
		rows, err := db.QueryContext(opCtx, `SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='cognara_fg_revocations'`)
		if err != nil {
			return fmt.Errorf("validate cognara_fg_revocations columns (mysql): %w", err)
		}
		defer rows.Close()
		for rows.Next() {
			var col string
			if err := rows.Scan(&col); err != nil {
				return fmt.Errorf("scan cognara_fg_revocations column (mysql): %w", err)
			}
			found[strings.ToLower(strings.TrimSpace(col))] = true
		}
		if err := rows.Err(); err != nil {
			return fmt.Errorf("validate cognara_fg_revocations columns (mysql): %w", err)
		}
	case "postgres":
		rows, err := db.QueryContext(opCtx, `SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'cognara_fg_revocations'`)
		if err != nil {
			return fmt.Errorf("validate cognara_fg_revocations columns (postgres): %w", err)
		}
		defer rows.Close()
		for rows.Next() {
			var col string
			if err := rows.Scan(&col); err != nil {
				return fmt.Errorf("scan cognara_fg_revocations column (postgres): %w", err)
			}
			found[strings.ToLower(strings.TrimSpace(col))] = true
		}
		if err := rows.Err(); err != nil {
			return fmt.Errorf("validate cognara_fg_revocations columns (postgres): %w", err)
		}
	}

	if len(found) == 0 {
		return errors.New("cognara_fg_revocations table missing; run cognara-migrate-revocations --apply explicitly")
	}
	for col := range requiredRevocationColumns {
		if !found[col] {
			return fmt.Errorf("cognara_fg_revocations schema incompatible: missing column %q; run cognara-migrate-revocations --apply explicitly", col)
		}
	}
	return nil
}

// NewSQLRevocationStore attaches to an already-migrated `cognara_fg_revocations`
// table on SQLite, MySQL, or PostgreSQL. It performs read-only schema
// validation and fails closed without running DDL if the explicit migration
// has not been applied.
func NewSQLRevocationStore(ctx context.Context, db *sql.DB, dialect string) (*SQLRevocationStore, error) {
	if db == nil {
		return nil, errors.New("sql revocation store requires a non-nil database handle")
	}
	normalized, err := normalizeSQLRevocationDialect(dialect)
	if err != nil {
		return nil, err
	}
	if err := ValidateSQLRevocationSchema(ctx, db, normalized); err != nil {
		return nil, err
	}
	return &SQLRevocationStore{
		db:      db,
		dialect: normalized,
		now:     time.Now,
	}, nil
}

// SetNow overrides the wall clock used for expiry checks and pruning in tests.
func (s *SQLRevocationStore) SetNow(fn func() time.Time) {
	if s == nil {
		return
	}
	if fn == nil {
		s.now = time.Now
		return
	}
	s.now = fn
}

func (s *SQLRevocationStore) currentTime() time.Time {
	if s != nil && s.now != nil {
		return s.now().UTC()
	}
	return time.Now().UTC()
}

func withRevocationTimeout(parent context.Context) (context.Context, context.CancelFunc) {
	if parent == nil {
		parent = context.Background()
	}
	if _, hasDeadline := parent.Deadline(); hasDeadline {
		return parent, func() {}
	}
	return context.WithTimeout(parent, defaultSQLRevocationTimeout)
}

// RevokeToken implements TokenRevoker using a bounded background context.
func (s *SQLRevocationStore) RevokeToken(jti string, expiresAt time.Time) {
	_ = s.RevokeTokenContext(context.Background(), jti, expiresAt)
}

// RevokeSubjectBefore implements TokenRevoker using a bounded background context.
func (s *SQLRevocationStore) RevokeSubjectBefore(tenantID, userID string, cutoff time.Time) {
	_ = s.RevokeSubjectBeforeContext(context.Background(), tenantID, userID, cutoff)
}

// RevokeTokenContext durably revokes a specific JWT ID until expiresAt (or
// permanently when expiresAt is zero). A permanent revocation (0) never weakens
// to a finite expiry, and a finite expiry never moves backward.
func (s *SQLRevocationStore) RevokeTokenContext(ctx context.Context, jti string, expiresAt time.Time) error {
	if s == nil || s.db == nil {
		return errors.New("sql revocation store not initialized")
	}
	jti = strings.TrimSpace(jti)
	if jti == "" {
		return nil
	}
	var expNs int64
	if !expiresAt.IsZero() {
		expNs = expiresAt.UTC().UnixNano()
	}
	nowNs := s.currentTime().UnixNano()
	opCtx, cancel := withRevocationTimeout(ctx)
	defer cancel()

	var query string
	switch s.dialect {
	case "mysql":
		query = `INSERT INTO cognara_fg_revocations(kind, tenant_id, revocation_key, cutoff_unix_ns, updated_at_unix_ns)
VALUES(?, '', ?, ?, ?)
ON DUPLICATE KEY UPDATE
	cutoff_unix_ns = CASE
		WHEN VALUES(cutoff_unix_ns) = 0 OR cutoff_unix_ns = 0 THEN 0
		WHEN VALUES(cutoff_unix_ns) > cutoff_unix_ns THEN VALUES(cutoff_unix_ns)
		ELSE cutoff_unix_ns
	END,
	updated_at_unix_ns = VALUES(updated_at_unix_ns)`
	case "postgres":
		query = `INSERT INTO cognara_fg_revocations(kind, tenant_id, revocation_key, cutoff_unix_ns, updated_at_unix_ns)
VALUES($1, '', $2, $3, $4)
ON CONFLICT(kind, tenant_id, revocation_key) DO UPDATE SET
	cutoff_unix_ns = CASE
		WHEN EXCLUDED.cutoff_unix_ns = 0 OR cognara_fg_revocations.cutoff_unix_ns = 0 THEN 0
		WHEN EXCLUDED.cutoff_unix_ns > cognara_fg_revocations.cutoff_unix_ns THEN EXCLUDED.cutoff_unix_ns
		ELSE cognara_fg_revocations.cutoff_unix_ns
	END,
	updated_at_unix_ns = EXCLUDED.updated_at_unix_ns`
	default:
		query = `INSERT INTO cognara_fg_revocations(kind, tenant_id, revocation_key, cutoff_unix_ns, updated_at_unix_ns)
VALUES(?, '', ?, ?, ?)
ON CONFLICT(kind, tenant_id, revocation_key) DO UPDATE SET
	cutoff_unix_ns = CASE
		WHEN excluded.cutoff_unix_ns = 0 OR cognara_fg_revocations.cutoff_unix_ns = 0 THEN 0
		WHEN excluded.cutoff_unix_ns > cognara_fg_revocations.cutoff_unix_ns THEN excluded.cutoff_unix_ns
		ELSE cognara_fg_revocations.cutoff_unix_ns
	END,
	updated_at_unix_ns = excluded.updated_at_unix_ns`
	}
	_, err := s.db.ExecContext(opCtx, query, revocationKindToken, jti, expNs, nowNs)
	return err
}

// RevokeSubjectBeforeContext durably records a monotonic revocation cutoff for
// (tenantID, userID). Concurrent or out-of-order writes never move the cutoff
// backward.
func (s *SQLRevocationStore) RevokeSubjectBeforeContext(ctx context.Context, tenantID, userID string, cutoff time.Time) error {
	if s == nil || s.db == nil {
		return errors.New("sql revocation store not initialized")
	}
	tenantID = strings.TrimSpace(tenantID)
	userID = strings.TrimSpace(userID)
	if tenantID == "" || userID == "" {
		return nil
	}
	now := s.currentTime()
	if cutoff.IsZero() {
		cutoff = now
	}
	cutoffNs := cutoff.UTC().UnixNano()
	nowNs := now.UnixNano()
	opCtx, cancel := withRevocationTimeout(ctx)
	defer cancel()

	var query string
	switch s.dialect {
	case "mysql":
		query = `INSERT INTO cognara_fg_revocations(kind, tenant_id, revocation_key, cutoff_unix_ns, updated_at_unix_ns)
VALUES(?, ?, ?, ?, ?)
ON DUPLICATE KEY UPDATE
	cutoff_unix_ns = GREATEST(cutoff_unix_ns, VALUES(cutoff_unix_ns)),
	updated_at_unix_ns = VALUES(updated_at_unix_ns)`
	case "postgres":
		query = `INSERT INTO cognara_fg_revocations(kind, tenant_id, revocation_key, cutoff_unix_ns, updated_at_unix_ns)
VALUES($1, $2, $3, $4, $5)
ON CONFLICT(kind, tenant_id, revocation_key) DO UPDATE SET
	cutoff_unix_ns = GREATEST(cognara_fg_revocations.cutoff_unix_ns, EXCLUDED.cutoff_unix_ns),
	updated_at_unix_ns = EXCLUDED.updated_at_unix_ns`
	default:
		query = `INSERT INTO cognara_fg_revocations(kind, tenant_id, revocation_key, cutoff_unix_ns, updated_at_unix_ns)
VALUES(?, ?, ?, ?, ?)
ON CONFLICT(kind, tenant_id, revocation_key) DO UPDATE SET
	cutoff_unix_ns = CASE
		WHEN excluded.cutoff_unix_ns > cognara_fg_revocations.cutoff_unix_ns THEN excluded.cutoff_unix_ns
		ELSE cognara_fg_revocations.cutoff_unix_ns
	END,
	updated_at_unix_ns = excluded.updated_at_unix_ns`
	}
	_, err := s.db.ExecContext(opCtx, query, revocationKindSubject, tenantID, userID, cutoffNs, nowNs)
	return err
}

// IsRevoked checks both per-token JTI revocation and subject-wide cutoff in the
// shared SQL table. Any database error is returned so callers fail closed.
func (s *SQLRevocationStore) IsRevoked(ctx context.Context, in RevocationCheckInput) (bool, error) {
	if s == nil {
		return false, nil
	}
	if s.db == nil {
		return false, errors.New("sql revocation store not initialized")
	}
	nowNs := s.currentTime().UnixNano()
	opCtx, cancel := withRevocationTimeout(ctx)
	defer cancel()

	if jti := strings.TrimSpace(in.TokenID); jti != "" {
		var expNs int64
		query := `SELECT cutoff_unix_ns FROM cognara_fg_revocations WHERE kind = ? AND tenant_id = '' AND revocation_key = ?`
		if s.dialect == "postgres" {
			query = `SELECT cutoff_unix_ns FROM cognara_fg_revocations WHERE kind = $1 AND tenant_id = '' AND revocation_key = $2`
		}
		err := s.db.QueryRowContext(opCtx, query, revocationKindToken, jti).Scan(&expNs)
		if err == nil {
			if expNs == 0 || expNs > nowNs {
				return true, nil
			}
		} else if !errors.Is(err, sql.ErrNoRows) {
			return false, err
		}
	}

	if tenantID, userID := strings.TrimSpace(in.TenantID), strings.TrimSpace(in.UserID); tenantID != "" && userID != "" {
		var cutoffNs int64
		query := `SELECT cutoff_unix_ns FROM cognara_fg_revocations WHERE kind = ? AND tenant_id = ? AND revocation_key = ?`
		if s.dialect == "postgres" {
			query = `SELECT cutoff_unix_ns FROM cognara_fg_revocations WHERE kind = $1 AND tenant_id = $2 AND revocation_key = $3`
		}
		err := s.db.QueryRowContext(opCtx, query, revocationKindSubject, tenantID, userID).Scan(&cutoffNs)
		if err == nil {
			// Tokens without iat or issued at/before the cutoff fail closed.
			if in.IssuedAt.IsZero() || in.IssuedAt.UTC().UnixNano() <= cutoffNs {
				return true, nil
			}
		} else if !errors.Is(err, sql.ErrNoRows) {
			return false, err
		}
	}

	return false, nil
}

// PruneExpiredContext deletes expired finite per-token JTI rows while preserving
// permanent token revocations (cutoff_unix_ns = 0) and all subject cutoffs.
func (s *SQLRevocationStore) PruneExpiredContext(ctx context.Context) (int64, error) {
	if s == nil || s.db == nil {
		return 0, errors.New("sql revocation store not initialized")
	}
	nowNs := s.currentTime().UnixNano()
	opCtx, cancel := withRevocationTimeout(ctx)
	defer cancel()

	query := `DELETE FROM cognara_fg_revocations WHERE kind = ? AND cutoff_unix_ns > 0 AND cutoff_unix_ns <= ?`
	if s.dialect == "postgres" {
		query = `DELETE FROM cognara_fg_revocations WHERE kind = $1 AND cutoff_unix_ns > 0 AND cutoff_unix_ns <= $2`
	}
	res, err := s.db.ExecContext(opCtx, query, revocationKindToken, nowNs)
	if err != nil {
		return 0, err
	}
	n, _ := res.RowsAffected()
	return n, nil
}
