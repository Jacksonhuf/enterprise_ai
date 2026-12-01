package main

import (
	"bytes"
	"encoding/json"
	"path/filepath"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

func TestMigrateRevocationsCLISQLiteCheckThenApply(t *testing.T) {
	dbPath := filepath.Join(t.TempDir(), "revocations-cli.sqlite")
	noopEnv := func(string) string { return "" }

	// Reject ambiguous flags.
	var out, errBuf bytes.Buffer
	if code := run([]string{"--driver=sqlite", "--sqlite-path=" + dbPath}, &out, &errBuf, noopEnv); code != 2 {
		t.Fatalf("missing action: code=%d, want 2", code)
	}
	out.Reset()
	errBuf.Reset()
	if code := run([]string{"--driver=sqlite", "--sqlite-path=" + dbPath, "--check", "--apply"}, &out, &errBuf, noopEnv); code != 2 {
		t.Fatalf("both actions: code=%d, want 2", code)
	}

	// Read-only --check fails on unmigrated DB and MUST NOT create the table.
	out.Reset()
	errBuf.Reset()
	if code := run([]string{"--driver=sqlite", "--sqlite-path=" + dbPath, "--check"}, &out, &errBuf, noopEnv); code != 1 {
		t.Fatalf("unmigrated --check: code=%d, want 1 (stdout=%s stderr=%s)", code, out.String(), errBuf.String())
	}
	var rep report
	if err := json.Unmarshal(out.Bytes(), &rep); err != nil || rep.Ready || rep.Action != "check" {
		t.Fatalf("unexpected unmigrated check report: err=%v rep=%+v", err, rep)
	}

	// Second --check still fails (proving first --check performed zero DDL).
	out.Reset()
	errBuf.Reset()
	if code := run([]string{"--driver=sqlite", "--sqlite-path=" + dbPath, "--check"}, &out, &errBuf, noopEnv); code != 1 {
		t.Fatalf("second unmigrated --check: code=%d, want 1", code)
	}

	// Explicit --apply creates and validates the table idempotently.
	for i := 0; i < 2; i++ {
		out.Reset()
		errBuf.Reset()
		if code := run([]string{"--driver=sqlite", "--sqlite-path=" + dbPath, "--apply"}, &out, &errBuf, noopEnv); code != 0 {
			t.Fatalf("apply #%d failed: code=%d stderr=%s", i+1, code, errBuf.String())
		}
		rep = report{}
		if err := json.Unmarshal(out.Bytes(), &rep); err != nil || !rep.Ready || rep.Action != "apply" {
			t.Fatalf("unexpected apply report: err=%v rep=%+v", err, rep)
		}
	}

	// --check now succeeds.
	out.Reset()
	errBuf.Reset()
	if code := run([]string{"--driver=sqlite", "--sqlite-path=" + dbPath, "--check"}, &out, &errBuf, noopEnv); code != 0 {
		t.Fatalf("post-apply --check failed: code=%d stdout=%s stderr=%s", code, out.String(), errBuf.String())
	}
	rep = report{}
	if err := json.Unmarshal(out.Bytes(), &rep); err != nil || !rep.Ready || rep.Action != "check" {
		t.Fatalf("unexpected post-apply check report: err=%v rep=%+v", err, rep)
	}
}

func TestMigrateRevocationsCLIMySQLCheckThenApply(t *testing.T) {
	dsn := testsupport.MySQLDSN(t)
	getenv := func(k string) string {
		if k == "TEST_MYSQL_REV_DSN" {
			return dsn
		}
		return ""
	}
	var out, errBuf bytes.Buffer
	if code := run([]string{"--driver=mysql", "--mysql-dsn-env=TEST_MYSQL_REV_DSN", "--check"}, &out, &errBuf, getenv); code != 1 {
		t.Fatalf("unmigrated mysql --check: code=%d stdout=%s stderr=%s", code, out.String(), errBuf.String())
	}
	out.Reset()
	errBuf.Reset()
	if code := run([]string{"--driver=mysql", "--mysql-dsn-env=TEST_MYSQL_REV_DSN", "--apply"}, &out, &errBuf, getenv); code != 0 {
		t.Fatalf("mysql --apply failed: code=%d stdout=%s stderr=%s", code, out.String(), errBuf.String())
	}
	out.Reset()
	errBuf.Reset()
	if code := run([]string{"--driver=mysql", "--mysql-dsn-env=TEST_MYSQL_REV_DSN", "--check"}, &out, &errBuf, getenv); code != 0 {
		t.Fatalf("post-apply mysql --check failed: code=%d stdout=%s stderr=%s", code, out.String(), errBuf.String())
	}
}
