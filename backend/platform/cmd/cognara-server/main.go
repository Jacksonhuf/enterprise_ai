// cognara-server is the host-free Cognara F/G production entry.
// It does not start WeKnora cmd/server, dig container wiring, or demo identities.
package main

import (
	"context"
	"flag"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	api "github.com/Tencent/WeKnora/internal/platform/api"
)

func main() {
	listenFlag := flag.String("listen", "", "HTTP listen address (overrides COGNARA_LISTEN_ADDR)")
	flag.Parse()

	runtime, err := api.NewStandaloneRuntimeFromEnv()
	if err != nil {
		log.Fatalf("cognara-server: %v", err)
	}
	defer func() {
		if err := runtime.Cleanup(); err != nil {
			log.Printf("cognara-server cleanup: %v", err)
		}
	}()

	addr := strings.TrimSpace(*listenFlag)
	if addr == "" {
		addr = api.StandaloneListenAddr()
	}
	listener, err := net.Listen("tcp", addr)
	if err != nil {
		log.Fatalf("cognara-server listen %s: %v", addr, err)
	}

	server := &http.Server{
		Addr:              listener.Addr().String(),
		Handler:           runtime.Handler,
		ReadHeaderTimeout: 5 * time.Second,
	}
	log.Printf("cognara-server listening on http://%s (AuthKit required, WeKnora cmd/server not used)", listener.Addr())

	shutdown := make(chan os.Signal, 1)
	signal.Notify(shutdown, os.Interrupt, syscall.SIGTERM)
	defer signal.Stop(shutdown)

	errCh := make(chan error, 1)
	go func() {
		if err := server.Serve(listener); err != nil && err != http.ErrServerClosed {
			errCh <- err
		}
		close(errCh)
	}()

	select {
	case <-shutdown:
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		if err := server.Shutdown(ctx); err != nil {
			log.Fatalf("cognara-server shutdown: %v", err)
		}
	case err := <-errCh:
		if err != nil {
			log.Fatalf("cognara-server: %v", err)
		}
	}
}
