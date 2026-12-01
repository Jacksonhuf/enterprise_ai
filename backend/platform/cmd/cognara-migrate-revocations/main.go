package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/go-sql-driver/mysql"
	_ "github.com/jackc/pgx/v5/stdlib"
	_ "github.com/mattn/go-sqlite3"

	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type report struct {
	Driver string `json:"driver"`
	Action string `json:"action"`
	Table  string `json:"table"`
	Ready  bool   `json:"ready"`
	Error  string `json:"error,omitempty"`
}

func openDB(driver, sqlitePath, dsn string) (*sql.DB, string, error) {
	switch strings.ToLower(strings.TrimSpace(driver)) {
	case "sqlite", "sqlite3":
		if strings.TrimSpace(sqlitePath) == "" {
			return nil, "", fmt.Errorf("--sqlite-path is required when --driver=sqlite")
		}
		abs, err := filepath.Abs(sqlitePath)
		if err != nil {
			return nil, "", err
		}
		if err := os.MkdirAll(filepath.Dir(abs), 0o700); err != nil {
			return nil, "", err
		}
		f, err := os.OpenFile(abs, os.O_CREATE|os.O_RDWR, 0o600)
		if err != nil {
			return nil, "", err
		}
		_ = f.Close()
		u := url.URL{Scheme: "file", Path: abs}
		db, err := sql.Open("sqlite3", u.String()+"?_busy_timeout=5000&_txlock=immediate&_journal_mode=WAL")
		if err != nil {
			return nil, "", err
		}
		db.SetMaxOpenConns(1)
		return db, "sqlite", nil
	case "mysql":
		cfg, err := mysql.ParseDSN(dsn)
		if err != nil || cfg.DBName == "" || cfg.MultiStatements {
			return nil, "", fmt.Errorf("invalid MySQL DSN configuration")
		}
		cfg.Timeout = 5 * time.Second
		cfg.ReadTimeout = 5 * time.Second
		cfg.WriteTimeout = 5 * time.Second
		db, err := sql.Open("mysql", cfg.FormatDSN())
		if err != nil {
			return nil, "", err
		}
		return db, "mysql", nil
	case "postgres", "postgresql":
		if strings.TrimSpace(dsn) == "" {
			return nil, "", fmt.Errorf("PostgreSQL DSN environment variable is empty")
		}
		db, err := sql.Open("pgx", dsn)
		if err != nil {
			return nil, "", err
		}
		return db, "postgres", nil
	default:
		return nil, "", fmt.Errorf("unsupported --driver %q (expected sqlite, mysql, or postgres)", driver)
	}
}

func run(args []string, stdout, stderr io.Writer, getenv func(string) string) int {
	flags := flag.NewFlagSet("cognara-migrate-revocations", flag.ContinueOnError)
	flags.SetOutput(stderr)
	driver := flags.String("driver", "mysql", "SQL store driver: sqlite, mysql, or postgres")
	sqlitePath := flags.String("sqlite-path", "", "SQLite file path when --driver=sqlite")
	mysqlEnv := flags.String("mysql-dsn-env", "COGNARA_MYSQL_DSN", "MySQL DSN environment variable; never pass a DSN on argv")
	postgresEnv := flags.String("postgres-dsn-env", "COGNARA_POSTGRES_DSN", "PostgreSQL DSN environment variable; never pass a DSN on argv")
	check := flags.Bool("check", false, "read-only check that cognara_fg_revocations exists and matches schema")
	apply := flags.Bool("apply", false, "explicitly create and validate cognara_fg_revocations")
	if err := flags.Parse(args); err != nil {
		return 2
	}
	if flags.NArg() != 0 || (*check == *apply) {
		_, _ = io.WriteString(stderr, "choose exactly one of --check or --apply\n")
		return 2
	}

	var dsn string
	switch strings.ToLower(strings.TrimSpace(*driver)) {
	case "mysql":
		dsn = getenv(*mysqlEnv)
	case "postgres", "postgresql":
		dsn = getenv(*postgresEnv)
	}
	db, normalized, err := openDB(*driver, *sqlitePath, dsn)
	if err != nil {
		_, _ = io.WriteString(stderr, err.Error()+"\n")
		return 1
	}
	defer db.Close()

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := db.PingContext(ctx); err != nil {
		_, _ = io.WriteString(stderr, fmt.Sprintf("database ping failed: %v\n", err))
		return 1
	}

	if *check {
		err := governance.ValidateSQLRevocationSchema(ctx, db, normalized)
		out := report{
			Driver: normalized,
			Action: "check",
			Table:  "cognara_fg_revocations",
			Ready:  err == nil,
		}
		if err != nil {
			out.Error = err.Error()
		}
		if json.NewEncoder(stdout).Encode(out) != nil {
			_, _ = io.WriteString(stderr, "revocation check output failed\n")
			return 1
		}
		if err != nil {
			return 1
		}
		return 0
	}

	if err := governance.MigrateSQLRevocationSchema(ctx, db, normalized); err != nil {
		_, _ = io.WriteString(stderr, err.Error()+"\n")
		return 1
	}
	out := report{
		Driver: normalized,
		Action: "apply",
		Table:  "cognara_fg_revocations",
		Ready:  true,
	}
	if json.NewEncoder(stdout).Encode(out) != nil {
		_, _ = io.WriteString(stderr, "revocation apply output failed\n")
		return 1
	}
	return 0
}

func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr, os.Getenv)) }
