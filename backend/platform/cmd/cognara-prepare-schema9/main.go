// cognara-prepare-schema9 upgrades an existing MySQL database through schema 9 (outbox split).
// Development/CI helper only; requires --demo and a dedicated COGNARA_MYSQL_DSN.
package main

import (
	"context"
	"flag"
	"log"
	"os"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func main() {
	demo := flag.Bool("demo", false, "explicitly allow development-only schema upgrade")
	dsnEnv := flag.String("mysql-dsn-env", "COGNARA_MYSQL_DSN", "environment variable containing the MySQL DSN")
	flag.Parse()
	if !*demo {
		log.Fatal("Pass --demo; do not run against production databases.")
	}
	dsn := os.Getenv(*dsnEnv)
	if dsn == "" {
		log.Fatal("MySQL DSN missing")
	}
	if err := app.PrepareSchema9IntegrationDB(context.Background(), dsn); err != nil {
		log.Fatal(err)
	}
	log.Println("MySQL schema9 ready")
}