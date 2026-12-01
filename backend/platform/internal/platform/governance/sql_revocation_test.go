package governance

import (
	"context"
	"database/sql"
	"fmt"
	"net/url"
	"path/filepath"
	"sync"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
	_ "github.com/go-sql-driver/mysql"
	_ "github.com/mattn/go-sqlite3"
)

func openTestSQLiteDB(t *testing.T, path string) *sql.DB {
	t.Helper()
	u := url.URL{Scheme: "file", Path: path}
	db, err := sql.Open("sqlite3", u.String()+"?_busy_timeout=5000&_txlock=immediate&_journal_mode=WAL")
	if err != nil {
		t.Fatalf("open sqlite: %v", err)
	}
	db.SetMaxOpenConns(1)
	t.Cleanup(func() { _ = db.Close() })
	return db
}

func TestSQLRevocationStoreSQLiteLifecycleDualInstanceRestartAndFailClosed(t *testing.T) {
	ctx := context.Background()
	dbPath := filepath.Join(t.TempDir(), "revocations.sqlite")

	// Reject nil db or unsupported dialect.
	if _, err := NewSQLRevocationStore(ctx, nil, "sqlite"); err == nil {
		t.Fatal("expected error for nil db")
	}
	dbA := openTestSQLiteDB(t, dbPath)
	if _, err := NewSQLRevocationStore(ctx, dbA, "oracle"); err == nil {
		t.Fatal("expected error for unsupported dialect")
	}

	now := time.Date(2026, 12, 1, 13, 0, 0, 0, time.UTC)
	clock := func() time.Time { return now }

	// Runtime startup MUST fail closed on an unmigrated DB and MUST NOT auto-create the table.
	if _, err := NewSQLRevocationStore(ctx, dbA, "sqlite"); err == nil {
		t.Fatal("expected fail-closed error on unmigrated sqlite db")
	}
	var tableCount int
	if err := dbA.QueryRow(`SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='cognara_fg_revocations'`).Scan(&tableCount); err != nil || tableCount != 0 {
		t.Fatalf("NewSQLRevocationStore must not execute DDL on startup: count=%d err=%v", tableCount, err)
	}

	// Explicit migration creates and validates the table.
	if err := MigrateSQLRevocationSchema(ctx, dbA, "sqlite"); err != nil {
		t.Fatalf("MigrateSQLRevocationSchema sqlite: %v", err)
	}

	storeA, err := NewSQLRevocationStore(ctx, dbA, "sqlite")
	if err != nil {
		t.Fatalf("NewSQLRevocationStore A: %v", err)
	}
	storeA.SetNow(clock)

	dbB := openTestSQLiteDB(t, dbPath)
	storeB, err := NewSQLRevocationStore(ctx, dbB, "sqlite")
	if err != nil {
		t.Fatalf("NewSQLRevocationStore B: %v", err)
	}
	storeB.SetNow(clock)

	// 1. Per-token JTI revocation on A is immediately visible on B.
	if err := storeA.RevokeTokenContext(ctx, "jti-short", now.Add(10*time.Minute)); err != nil {
		t.Fatalf("revoke short jti: %v", err)
	}
	if err := storeA.RevokeTokenContext(ctx, "jti-perm", time.Time{}); err != nil {
		t.Fatalf("revoke perm jti: %v", err)
	}
	// Attempting to weaken a permanent token revocation to finite expiry must preserve permanence (0).
	if err := storeB.RevokeTokenContext(ctx, "jti-perm", now.Add(1*time.Minute)); err != nil {
		t.Fatalf("re-revoke perm jti: %v", err)
	}

	revoked, err := storeB.IsRevoked(ctx, RevocationCheckInput{TokenID: "jti-short"})
	if err != nil || !revoked {
		t.Fatalf("storeB jti-short: revoked=%v err=%v, want true nil", revoked, err)
	}
	revoked, err = storeB.IsRevoked(ctx, RevocationCheckInput{TokenID: "jti-other"})
	if err != nil || revoked {
		t.Fatalf("storeB jti-other: revoked=%v err=%v, want false nil", revoked, err)
	}

	// 2. Subject cutoff on A is monotonic and tenant-scoped across A & B.
	cutoff := now
	if err := storeA.RevokeSubjectBeforeContext(ctx, "42", "alice", cutoff); err != nil {
		t.Fatalf("revoke subject: %v", err)
	}
	// Earlier cutoff must NOT move the stored cutoff backward.
	if err := storeB.RevokeSubjectBeforeContext(ctx, "42", "alice", cutoff.Add(-5*time.Minute)); err != nil {
		t.Fatalf("older cutoff write: %v", err)
	}
	for _, tc := range []struct {
		name string
		in   RevocationCheckInput
		want bool
	}{
		{"zero_iat_fails_closed", RevocationCheckInput{TenantID: "42", UserID: "alice"}, true},
		{"at_cutoff_revoked", RevocationCheckInput{TenantID: "42", UserID: "alice", IssuedAt: cutoff}, true},
		{"before_cutoff_revoked", RevocationCheckInput{TenantID: "42", UserID: "alice", IssuedAt: cutoff.Add(-time.Second)}, true},
		{"after_cutoff_allowed", RevocationCheckInput{TenantID: "42", UserID: "alice", IssuedAt: cutoff.Add(time.Second)}, false},
		{"other_tenant_unaffected", RevocationCheckInput{TenantID: "43", UserID: "alice", IssuedAt: cutoff.Add(-time.Second)}, false},
		{"other_user_unaffected", RevocationCheckInput{TenantID: "42", UserID: "bob", IssuedAt: cutoff.Add(-time.Second)}, false},
	} {
		got, err := storeB.IsRevoked(ctx, tc.in)
		if err != nil || got != tc.want {
			t.Fatalf("%s: got (%v, %v), want (%v, nil)", tc.name, got, err, tc.want)
		}
	}

	// 3. PruneExpiredContext deletes expired finite tokens but preserves permanent tokens & subject cutoffs.
	now = now.Add(15 * time.Minute)
	pruned, err := storeB.PruneExpiredContext(ctx)
	if err != nil || pruned != 1 {
		t.Fatalf("PruneExpiredContext: pruned=%d err=%v, want 1 nil", pruned, err)
	}
	if got, err := storeA.IsRevoked(ctx, RevocationCheckInput{TokenID: "jti-short"}); err != nil || got {
		t.Fatalf("expired jti-short should not be revoked: got=%v err=%v", got, err)
	}
	if got, err := storeA.IsRevoked(ctx, RevocationCheckInput{TokenID: "jti-perm"}); err != nil || !got {
		t.Fatalf("permanent jti-perm must stay revoked after prune: got=%v err=%v", got, err)
	}
	if got, err := storeA.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: "alice", IssuedAt: cutoff}); err != nil || !got {
		t.Fatalf("subject cutoff must stay revoked after prune: got=%v err=%v", got, err)
	}

	// 4. Restart simulation: open a fresh handle C against the same SQLite file.
	dbC := openTestSQLiteDB(t, dbPath)
	storeC, err := NewSQLRevocationStore(ctx, dbC, "sqlite")
	if err != nil {
		t.Fatalf("NewSQLRevocationStore C: %v", err)
	}
	storeC.SetNow(clock)
	if got, err := storeC.IsRevoked(ctx, RevocationCheckInput{TokenID: "jti-perm"}); err != nil || !got {
		t.Fatalf("restarted storeC jti-perm: got=%v err=%v", got, err)
	}
	if got, err := storeC.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: "alice", IssuedAt: cutoff}); err != nil || !got {
		t.Fatalf("restarted storeC subject cutoff: got=%v err=%v", got, err)
	}

	// 5. Concurrent out-of-order subject cutoff writes converge to the maximum cutoff without races.
	var wg sync.WaitGroup
	base := now
	for i := 0; i < 16; i++ {
		wg.Add(1)
		offset := time.Duration(i) * time.Second
		go func(off time.Duration) {
			defer wg.Done()
			_ = storeC.RevokeSubjectBeforeContext(ctx, "42", "race-user", base.Add(off))
		}(offset)
	}
	wg.Wait()
	maxCutoff := base.Add(15 * time.Second)
	if got, err := storeC.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: "race-user", IssuedAt: maxCutoff}); err != nil || !got {
		t.Fatalf("concurrent max cutoff not preserved: got=%v err=%v", got, err)
	}
	if got, err := storeC.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: "race-user", IssuedAt: maxCutoff.Add(time.Second)}); err != nil || got {
		t.Fatalf("post-max-cutoff token unexpectedly revoked: got=%v err=%v", got, err)
	}

	// 6. Closed DB fails closed with non-nil errors on both read and write.
	if err := dbC.Close(); err != nil {
		t.Fatal(err)
	}
	if _, err := storeC.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: "alice", IssuedAt: now}); err == nil {
		t.Fatal("closed DB IsRevoked must return an error so callers fail closed")
	}
	if err := storeC.RevokeSubjectBeforeContext(ctx, "42", "alice", now.Add(time.Minute)); err == nil {
		t.Fatal("closed DB RevokeSubjectBeforeContext must return an error")
	}
}

func TestSQLRevocationStoreMySQLDualConnectionMonotonicAndPrune(t *testing.T) {
	dsn := testsupport.MySQLDSN(t)
	ctx := context.Background()
	dbA, err := sql.Open("mysql", dsn)
	if err != nil {
		t.Fatalf("open mysql A: %v", err)
	}
	defer dbA.Close()
	dbB, err := sql.Open("mysql", dsn)
	if err != nil {
		t.Fatalf("open mysql B: %v", err)
	}
	defer dbB.Close()

	// Unmigrated MySQL must fail closed without creating cognara_fg_revocations.
	if _, err := NewSQLRevocationStore(ctx, dbA, "mysql"); err == nil {
		t.Fatal("expected fail-closed error on unmigrated mysql db")
	}
	var mysqlTableCount int
	if err := dbA.QueryRow(`SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='cognara_fg_revocations'`).Scan(&mysqlTableCount); err != nil || mysqlTableCount != 0 {
		t.Fatalf("NewSQLRevocationStore must not execute DDL on MySQL startup: count=%d err=%v", mysqlTableCount, err)
	}
	if err := MigrateSQLRevocationSchema(ctx, dbA, "mysql"); err != nil {
		t.Fatalf("MigrateSQLRevocationSchema mysql: %v", err)
	}

	storeA, err := NewSQLRevocationStore(ctx, dbA, "mysql")
	if err != nil {
		t.Fatalf("NewSQLRevocationStore mysql A: %v", err)
	}
	storeB, err := NewSQLRevocationStore(ctx, dbB, "mysql")
	if err != nil {
		t.Fatalf("NewSQLRevocationStore mysql B: %v", err)
	}

	now := time.Date(2026, 12, 1, 14, 0, 0, 0, time.UTC)
	storeA.SetNow(func() time.Time { return now })
	storeB.SetNow(func() time.Time { return now })

	suffix := fmt.Sprintf("%d", time.Now().UnixNano())
	jtiFinite := "mysql-jti-finite-" + suffix
	jtiPerm := "mysql-jti-perm-" + suffix
	user := "mysql-user-" + suffix

	if err := storeA.RevokeTokenContext(ctx, jtiFinite, now.Add(5*time.Minute)); err != nil {
		t.Fatalf("mysql revoke finite jti: %v", err)
	}
	if err := storeA.RevokeTokenContext(ctx, jtiPerm, time.Time{}); err != nil {
		t.Fatalf("mysql revoke perm jti: %v", err)
	}
	if err := storeB.RevokeTokenContext(ctx, jtiPerm, now.Add(time.Minute)); err != nil {
		t.Fatalf("mysql weaken perm jti attempt: %v", err)
	}
	if got, err := storeB.IsRevoked(ctx, RevocationCheckInput{TokenID: jtiFinite}); err != nil || !got {
		t.Fatalf("mysql B finite jti: got=%v err=%v", got, err)
	}

	// Concurrent subject cutoffs across both MySQL connections converge to max.
	var wg sync.WaitGroup
	for i := 0; i < 12; i++ {
		wg.Add(1)
		go func(idx int) {
			defer wg.Done()
			st := storeA
			if idx%2 == 1 {
				st = storeB
			}
			_ = st.RevokeSubjectBeforeContext(ctx, "42", user, now.Add(time.Duration(idx)*time.Second))
		}(i)
	}
	wg.Wait()
	maxCutoff := now.Add(11 * time.Second)
	if got, err := storeB.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: user, IssuedAt: maxCutoff}); err != nil || !got {
		t.Fatalf("mysql B max subject cutoff not enforced: got=%v err=%v", got, err)
	}
	if got, err := storeA.IsRevoked(ctx, RevocationCheckInput{TenantID: "42", UserID: user, IssuedAt: maxCutoff.Add(time.Second)}); err != nil || got {
		t.Fatalf("mysql A post-cutoff token unexpectedly revoked: got=%v err=%v", got, err)
	}

	now = now.Add(10 * time.Minute)
	if _, err := storeB.PruneExpiredContext(ctx); err != nil {
		t.Fatalf("mysql prune: %v", err)
	}
	if got, err := storeA.IsRevoked(ctx, RevocationCheckInput{TokenID: jtiFinite}); err != nil || got {
		t.Fatalf("mysql expired jti stayed revoked: got=%v err=%v", got, err)
	}
	if got, err := storeA.IsRevoked(ctx, RevocationCheckInput{TokenID: jtiPerm}); err != nil || !got {
		t.Fatalf("mysql permanent jti lost on prune: got=%v err=%v", got, err)
	}
}
