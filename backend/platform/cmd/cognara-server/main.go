// cognara-server is the production Cognara F/G HTTP process.
// It does not start WeKnora cmd/server, dig containers, or native Session routes.
package main

import (
	"context"
	"flag"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
)

func main() {
	flag.Parse()

	cfg, err := api.FormalPlatformConfigFromEnv()
	if err != nil {
		log.Fatal(err)
	}
	if !cfg.Enabled {
		log.Fatal("cognara-server requires COGNARA_FORMAL_ENABLED=true")
	}
	if err := cfg.Validate(); err != nil {
		log.Fatal(err)
	}

	server, cleanup, err := api.BuildStandaloneFormalServer(cfg)
	if err != nil {
		log.Fatal(err)
	}
	defer func() {
		if cleanErr := cleanup(); cleanErr != nil {
			log.Printf("cognara-server cleanup: %v", cleanErr)
		}
	}()

	addr := cfg.ListenAddr
	listener, err := net.Listen("tcp", addr)
	if err != nil {
		log.Fatalf("listen %s: %v", addr, err)
	}

	httpServer := &http.Server{
		Addr:              listener.Addr().String(),
		Handler:           server.Handler(),
		ReadHeaderTimeout: 5 * time.Second,
	}

	ch := make(chan os.Signal, 1)
	signal.Notify(ch, os.Interrupt, syscall.SIGTERM)
	defer signal.Stop(ch)

	go func() {
		if serveErr := httpServer.Serve(listener); serveErr != nil && serveErr != http.ErrServerClosed {
			log.Print(serveErr)
		}
	}()

	log.Printf("Cognara production API http://%s (AuthKit required; WeKnora host mixing disabled)", listener.Addr())
	<-ch

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := httpServer.Shutdown(ctx); err != nil {
		log.Printf("shutdown: %v", err)
	}
}
