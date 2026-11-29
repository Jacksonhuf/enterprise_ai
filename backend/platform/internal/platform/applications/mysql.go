package applications

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"github.com/go-sql-driver/mysql"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	defaultMySQLMaxOpenConns = 4
	defaultMySQLMaxIdleConns = 2
)

func mysqlPoolSettings() (int, int, error) {
	maxOpen, err := mysqlPoolEnvInt("COGNARA_MYSQL_MAX_OPEN_CONNS", defaultMySQLMaxOpenConns, 1)
	if err != nil {
		return 0, 0, err
	}
	maxIdle, err := mysqlPoolEnvInt("COGNARA_MYSQL_MAX_IDLE_CONNS", defaultMySQLMaxIdleConns, 0)
	if err != nil {
		return 0, 0, err
	}
	if maxIdle > maxOpen {
		return 0, 0, errors.New("invalid MySQL pool configuration")
	}
	return maxOpen, maxIdle, nil
}

func mysqlPoolEnvInt(name string, fallback int, minimum int) (int, error) {
	raw := strings.TrimSpace(os.Getenv(name))
	if raw == "" {
		return fallback, nil
	}
	value, err := strconv.Atoi(raw)
	if err != nil || value < minimum || value > 256 {
		return 0, errors.New("invalid MySQL pool configuration")
	}
	return value, nil
}

// OpenMySQL is an explicit validation adapter; production normalized tables remain separate work.
func OpenMySQL(dsn string) (*Store, error) { return OpenMySQLContext(context.Background(), dsn) }
func OpenMySQLContext(parent context.Context, dsn string) (*Store, error) {
	cfg, e := mysql.ParseDSN(dsn)
	if e != nil || cfg.DBName == "" || cfg.MultiStatements {
		return nil, errors.New("invalid MySQL database configuration")
	}
	cfg.Timeout = 5 * time.Second
	cfg.ReadTimeout = 5 * time.Second
	cfg.WriteTimeout = 5 * time.Second
	maxOpen, maxIdle, err := mysqlPoolSettings()
	if err != nil {
		return nil, err
	}
	db, e := sql.Open("mysql", cfg.FormatDSN())
	if e != nil {
		return nil, errors.New("MySQL driver initialization failed")
	}
	db.SetMaxOpenConns(maxOpen)
	db.SetMaxIdleConns(maxIdle)
	db.SetConnMaxLifetime(30 * time.Minute)
	bad := func(message string) (*Store, error) { db.Close(); return nil, errors.New(message) }
	ctx, cancel := context.WithTimeout(parent, 10*time.Second)
	defer cancel()
	if e = db.PingContext(ctx); e != nil {
		return bad("MySQL connection unavailable")
	}
	// MySQL DDL commits independently. Never imply transactional migration rollback.
	if _, e = db.ExecContext(ctx, mysqlStateDDL); e != nil {
		return bad("MySQL schema initialization failed")
	}
	if e = validateMySQLStateSchema(ctx, db, cfg.DBName); e != nil {
		return bad("MySQL state schema incompatible; explicit migration required")
	}
	s := &Store{db: db, dialect: "mysql"}
	s.init()
	s.seed()
	raw, e := json.Marshal(s.state)
	if e != nil {
		return bad("MySQL initial state invalid")
	}
	// Concurrent initialization preserves the existing record, including unknown versions.
	if _, e = db.ExecContext(ctx, `INSERT INTO cognara_fg_state(id,schema_version,body) VALUES(1,1,?) ON DUPLICATE KEY UPDATE id=id`, string(raw)); e != nil {
		return bad("MySQL initial state unavailable")
	}
	// Do not activate schema3 merely because the read path can reconstruct it.
	// Writers/snapshots must be complete before startup may accept this version.
	startup, err := db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true, Isolation: sql.LevelRepeatableRead})
	if err != nil {
		return bad("MySQL stored state unavailable")
	}
	_, startupVersion, err := readStateRow(ctx, startup, false, true, true)
	if err != nil {
		startup.Rollback()
		return bad("MySQL stored state or schema version unsupported")
	}
	switch startupVersion {
	case 1, 2:
	case 3:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema3 application schema incompatible")
		}
		if _, _, err = readMySQLApplicationV3(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema3 application state incompatible")
		}
	case 4:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema4 application schema incompatible")
		}
		if err = validateMySQLGrantSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema4 grant schema incompatible")
		}
		if _, _, err = readMySQLApplicationV4(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema4 application state incompatible")
		}
	case 5:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema5 application schema incompatible")
		}
		if err = validateMySQLGrantSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema5 grant schema incompatible")
		}
		if err = validateMySQLSessionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema5 session schema incompatible")
		}
		if _, _, err = readMySQLApplicationV5(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema5 application state incompatible")
		}
	case 6:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema6 application schema incompatible")
		}
		if err = validateMySQLGrantSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema6 grant schema incompatible")
		}
		if err = validateMySQLSessionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema6 session schema incompatible")
		}
		if err = validateMySQLSettingsSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema6 settings schema incompatible")
		}
		if _, _, err = readMySQLApplicationV6(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema6 application state incompatible")
		}
	case 7:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema7 application schema incompatible")
		}
		if err = validateMySQLGrantSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema7 grant schema incompatible")
		}
		if err = validateMySQLSessionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema7 session schema incompatible")
		}
		if err = validateMySQLSettingsSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema7 settings schema incompatible")
		}
		if err = validateMySQLExceptionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema7 exception schema incompatible")
		}
		if _, _, err = readMySQLApplicationV7(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema7 application state incompatible")
		}
	case 8:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 application schema incompatible")
		}
		if err = validateMySQLGrantSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 grant schema incompatible")
		}
		if err = validateMySQLSessionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 session schema incompatible")
		}
		if err = validateMySQLSettingsSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 settings schema incompatible")
		}
		if err = validateMySQLExceptionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 exception schema incompatible")
		}
		if err = validateMySQLUsageSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 usage schema incompatible")
		}
		if _, _, err = readMySQLApplicationV8(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema8 application state incompatible")
		}
	case 9:
		if err = validateMySQLApplicationSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 application schema incompatible")
		}
		if err = validateMySQLGrantSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 grant schema incompatible")
		}
		if err = validateMySQLSessionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 session schema incompatible")
		}
		if err = validateMySQLSettingsSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 settings schema incompatible")
		}
		if err = validateMySQLExceptionSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 exception schema incompatible")
		}
		if err = validateMySQLUsageSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 usage schema incompatible")
		}
		if err = validateMySQLOutboxSchema(ctx, startup); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 outbox schema incompatible")
		}
		if _, _, err = readMySQLApplicationV9(ctx, startup, true); err != nil {
			startup.Rollback()
			return bad("MySQL schema9 application state incompatible")
		}
	default:
		startup.Rollback()
		return bad("MySQL stored state or schema version unsupported")
	}
	if err = startup.Commit(); err != nil {
		return bad("MySQL stored state validation failed")
	}
	return s, nil
}

// Do not silently use a pre-existing table whose storage semantics differ.
func validateMySQLStateSchema(ctx context.Context, db *sql.DB, database string) error {
	var engine string
	if e := db.QueryRowContext(ctx, `SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=? AND TABLE_NAME='cognara_fg_state'`, database).Scan(&engine); e != nil {
		return e
	}
	if engine != "InnoDB" {
		return errors.New("transactional storage required")
	}
	rows, e := db.QueryContext(ctx, `SELECT COLUMN_NAME,DATA_TYPE,IS_NULLABLE,COLUMN_KEY,EXTRA FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=? AND TABLE_NAME='cognara_fg_state'`, database)
	if e != nil {
		return e
	}
	type column struct{ kind, nullable, key, extra string }
	columns := map[string]column{}
	for rows.Next() {
		var name string
		var c column
		if e = rows.Scan(&name, &c.kind, &c.nullable, &c.key, &c.extra); e != nil {
			rows.Close()
			return e
		}
		columns[name] = c
	}
	e = rows.Err()
	rows.Close()
	if e != nil {
		return e
	}
	if len(columns) != 3 {
		return errors.New("unexpected state columns")
	}
	for name, kind := range map[string]string{"id": "int", "schema_version": "int", "body": "json"} {
		c, ok := columns[name]
		if !ok || c.kind != kind || c.nullable != "NO" || c.extra != "" {
			return errors.New("incompatible state column")
		}
	}
	if columns["id"].key != "PRI" || columns["schema_version"].key == "PRI" || columns["body"].key == "PRI" {
		return errors.New("incompatible state primary key")
	}
	var unexpected int
	if e = db.QueryRowContext(ctx, `SELECT COUNT(*) FROM cognara_fg_state WHERE id<>1`).Scan(&unexpected); e != nil {
		return e
	}
	if unexpected != 0 {
		return errors.New("unexpected state rows")
	}
	return nil
}

const mysqlStateDDL = `CREATE TABLE IF NOT EXISTS cognara_fg_state (id INT PRIMARY KEY CHECK(id=1), schema_version INT NOT NULL, body JSON NOT NULL CHECK(JSON_TYPE(body)='OBJECT')) ENGINE=InnoDB`
