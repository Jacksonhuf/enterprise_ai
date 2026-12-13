// cognara-prepare-schema9 upgrades an existing MySQL database through schema 9 (outbox split).
// Development/CI helper only; requires --demo and a dedicated COGNARA_MYSQL_DSN.
package main

import (
	"context"
	"database/sql"
	"flag"
	"log"
	"os"

	_ "github.com/go-sql-driver/mysql"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func main() {
	demo := flag.Bool("demo", false, "explicitly allow development-only schema upgrade")
	dsnEnv := flag.String("mysql-dsn-env", "COGNARA_MYSQL_DSN", "environment variable containing the MySQL DSN")
	clearPendingOutbox := flag.Bool("clear-pending-outbox", false, "delete PENDING cognara_fg_outbox rows after upgrade (CI smoke isolation)")
	flag.Parse()
	if !*demo {
		log.Fatal("Pass --demo; do not run against production databases.")
	}
	dsn := os.Getenv(*dsnEnv)
	if dsn == "" {
		log.Fatal("MySQL DSN missing")
	}
	ctx := context.Background()
	if err := app.PrepareSchema9IntegrationDB(ctx, dsn); err != nil {
		log.Fatal(err)
	}
	if *clearPendingOutbox {
		n, err := clearPendingOutboxRows(ctx, dsn)
		if err != nil {
			log.Fatal(err)
		}
		log.Printf("cleared pending outbox rows: %d", n)
	}
	log.Println("MySQL schema9 ready")
}

func clearPendingOutboxRows(ctx context.Context, dsn string) (int64, error) {
	db, err := sql.Open("mysql", dsn)
	if err != nil {
		return 0, err
	}
	defer db.Close()
	res, err := db.ExecContext(ctx, `DELETE FROM cognara_fg_outbox WHERE status='PENDING'`)
	if err != nil {
		return 0, err
	}
	return res.RowsAffected()
}