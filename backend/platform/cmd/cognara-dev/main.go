// cognara-dev is an explicit loopback-only development host. It never starts Python DocReader or a sandbox.
package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"flag"
	"fmt"
	agentruntime "github.com/Tencent/WeKnora/internal/platform/adapters/runtime"
	api "github.com/Tencent/WeKnora/internal/platform/api"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/mockae"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

// An explicit shared key is only needed by the externally wired local stack.
// Without it, keep the isolated development host's ephemeral credential.
func developmentSigningKey(externalURL, configured string) ([]byte, error) {
	if externalURL != "" && configured != "" {
		if len(configured) < 32 {
			return nil, fmt.Errorf("COGNARA_SIGNING_KEY must be at least 32 bytes for external A/E")
		}
		return []byte(configured), nil
	}
	key := make([]byte, 32)
	if _, err := rand.Read(key); err != nil {
		return nil, err
	}
	return key, nil
}

func validCognitiveTimeout(timeout time.Duration) bool {
	return timeout >= time.Second && timeout <= 2*time.Minute
}

func main() {
	port := flag.Int("port", 8080, "loopback HTTP port")
	mockPort := flag.Int("mock-port", 8081, "A-E contract fixture port")
	storage := flag.String("storage", "json", "json, sqlite, postgres or mysql persistence")
	mysqlDSNEnv := flag.String("mysql-dsn-env", "COGNARA_MYSQL_DSN", "environment variable containing the MySQL DSN")
	dsnEnv := flag.String("postgres-dsn-env", "COGNARA_POSTGRES_DSN", "environment variable containing the PostgreSQL DSN")
	data := flag.String("data", ".devdata/state.json", "local F/G persistence path")
	modelConfig := flag.String("model-config", "", "non-secret model registry JSON; credentials are environment references")
	cognitiveURL := flag.String("cognitive-url", "", "external A-E base URL; empty starts the local fixture")
	cognitiveTimeout := flag.Duration("cognitive-timeout", 15*time.Second, "HTTP timeout for local A-E calls (1s to 2m)")
	demo := flag.Bool("demo", false, "explicitly allow local validation identities")
	validationOnlyModel := flag.Bool("validation-only-model", false, "force seeded channel-replenishment onto validation-only chat (CI/smoke)")
	flag.Parse()
	if !*demo {
		log.Fatal("This entry is development-only. Pass --demo; use cmd/cognara-server for production.")
	}
	if !validCognitiveTimeout(*cognitiveTimeout) {
		log.Fatal("--cognitive-timeout must be between 1s and 2m")
	}
	var store *app.Store
	var e error
	switch *storage {
	case "json":
		store, e = app.Open(*data)
	case "sqlite":
		store, e = app.OpenSQLite(*data)
	case "mysql":
		store, e = app.OpenMySQL(os.Getenv(*mysqlDSNEnv))
	case "postgres":
		store, e = app.OpenPostgres(os.Getenv(*dsnEnv))
	default:
		log.Fatal("unsupported storage adapter")
	}
	if e != nil {
		log.Fatal(e)
	}
	defer store.Close()
	if *validationOnlyModel {
		if e = app.ForceValidationOnlyPublishedApp(context.Background(), store); e != nil {
			log.Fatal(e)
		}
	}
	key, err := developmentSigningKey(*cognitiveURL, os.Getenv("COGNARA_SIGNING_KEY"))
	if err != nil {
		log.Fatal(err)
	}
	token := os.Getenv("COGNARA_SERVICE_TOKEN")
	if *cognitiveURL != "" {
		if token == "" {
			log.Fatal("external A-E requires COGNARA_SERVICE_TOKEN")
		}
	} else if token == "" {
		token = hex.EncodeToString(key)
	}
	addr := fmt.Sprintf("127.0.0.1:%d", *port)
	mockAddr := fmt.Sprintf("127.0.0.1:%d", *mockPort)
	baseURL := "http://" + mockAddr
	if *cognitiveURL != "" {
		baseURL = *cognitiveURL
	}
	client := &cognitive.Client{BaseURL: baseURL, ServiceToken: token, SigningKey: key}
	flag.Visit(func(f *flag.Flag) {
		if f.Name == "cognitive-timeout" {
			client.HTTP = &http.Client{Timeout: *cognitiveTimeout}
		}
	})
	models, err := agentruntime.Load(*modelConfig)
	if err != nil {
		log.Fatal(err)
	}
	server := &api.Server{
		AllowDemoIdentities: *demo,
		Models:              models, Store: store, Client: client, ServiceToken: token, SigningKey: key,
		PlatformURL:     os.Getenv("COGNARA_PLATFORM_URL"),
		PeerDeliveryURL: os.Getenv("COGNARA_PEER_DELIVERY_URL"),
		ABCBaseURL:      os.Getenv("ABC_BASE_URL"),
	}
	workerCtx, stopWorker := context.WithCancel(context.Background())
	workerDone := server.StartOutboxWorker(workerCtx, api.ParseOutboxFlushInterval())
	defer func() {
		stopWorker()
		// Registered after the Store.Close defer: drain before releasing storage.
		// HTTP shutdown has its own timeout; worker completion is not a hard deadline.
		<-workerDone
	}()
	servers := []*http.Server{{Addr: addr, Handler: server.Handler(), ReadHeaderTimeout: 5 * time.Second}}
	if *cognitiveURL == "" {
		servers = append(servers, &http.Server{Addr: mockAddr, Handler: mockae.New("http://"+addr, token).Handler(), ReadHeaderTimeout: 5 * time.Second})
	}
	listeners := []net.Listener{}
	for _, s := range servers {
		l, err := net.Listen("tcp", s.Addr)
		if err != nil {
			for _, old := range listeners {
				old.Close()
			}
			log.Fatal(err)
		}
		listeners = append(listeners, l)
	}
	ch := make(chan os.Signal, 1)
	signal.Notify(ch, os.Interrupt, syscall.SIGTERM)
	defer signal.Stop(ch)
	for i, s := range servers {
		go func(s *http.Server, l net.Listener) {
			if e := s.Serve(l); e != nil && e != http.ErrServerClosed {
				log.Print(e)
			}
		}(s, listeners[i])
	}
	log.Printf("Cognara validation API http://%s (validation identities; model execution follows the application release)", addr)
	<-ch
	stopWorker()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	for _, s := range servers {
		_ = s.Shutdown(ctx)
	}
}
