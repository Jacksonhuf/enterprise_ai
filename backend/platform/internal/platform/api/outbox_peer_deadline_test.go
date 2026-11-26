package api

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

type outboxDeadlineRoundTripper func(*http.Request) (*http.Response, error)

func (f outboxDeadlineRoundTripper) RoundTrip(r *http.Request) (*http.Response, error) {
	return f(r)
}

type outboxDeadlineOperation struct {
	name    string
	receipt string
	invoke  func(context.Context, *Server, string) (bool, error)
}

func outboxDeadlineOperations() []outboxDeadlineOperation {
	return []outboxDeadlineOperation{
		{
			name:    "mirror",
			receipt: "{\"event_id\":\"deadline-event\",\"receipt_status\":\"ACCEPTED\"}",
			invoke: func(ctx context.Context, s *Server, base string) (bool, error) {
				s.PlatformURL = base
				return s.outboxDeliverer(ctx)(app.OutboxEntry{}, app.Event{ID: "deadline-event", TenantID: "42"})
			},
		},
		{
			name:    "probe",
			receipt: "{\"event_id\":\"deadline-event\",\"receipt_status\":\"PRESENT\",\"producer\":\"G\"}",
			invoke: func(ctx context.Context, s *Server, base string) (bool, error) {
				return s.probePeerReceipt(ctx, base, "deadline-event")
			},
		},
	}
}

// These tests deliberately run serially: production currently uses http.DefaultClient.
func TestOutboxPeerRequestsAlwaysHaveDeadlineAndPreserveEarlierParent(t *testing.T) {
	for _, operation := range outboxDeadlineOperations() {
		for _, earlier := range []bool{false, true} {
			name := operation.name + "/default"
			if earlier {
				name = operation.name + "/earlier-parent"
			}
			t.Run(name, func(t *testing.T) {
				ctx := context.Background()
				cancel := func() {}
				if earlier {
					ctx, cancel = context.WithTimeout(ctx, time.Second)
				}
				defer cancel()
				parentDeadline, _ := ctx.Deadline()
				old := http.DefaultClient
				t.Cleanup(func() { http.DefaultClient = old })
				var requestContext context.Context
				http.DefaultClient = &http.Client{Transport: outboxDeadlineRoundTripper(func(r *http.Request) (*http.Response, error) {
					requestContext = r.Context()
					deadline, ok := r.Context().Deadline()
					if !ok {
						t.Error("outbox peer request has no deadline")
					} else if earlier {
						if !deadline.Equal(parentDeadline) {
							t.Error("request extended or replaced an earlier caller deadline")
						}
					} else if remaining := time.Until(deadline); remaining <= 0 || remaining > 10*time.Second {
						t.Error("request deadline exceeds the ten-second per-call budget")
					}
					if r.Header.Get("Authorization") != "Bearer fixture-service" {
						t.Error("service authentication changed")
					}
					return &http.Response{StatusCode: 200, Header: make(http.Header), Body: io.NopCloser(strings.NewReader(operation.receipt)), Request: r}, nil
				})}
				ok, err := operation.invoke(ctx, &Server{ServiceToken: "fixture-service"}, "http://peer.invalid")
				if !ok || err != nil {
					t.Fatal("valid receipt was not accepted", err)
				}
				if ctx.Err() != nil {
					t.Fatal("per-call cleanup canceled the caller context")
				}
				if requestContext == nil || requestContext.Err() != context.Canceled {
					t.Fatal("per-call context was not released after the receipt")
				}
			})
		}
	}
}

func TestOutboxPeerRequestsPropagateCallerCancellation(t *testing.T) {
	for _, operation := range outboxDeadlineOperations() {
		t.Run(operation.name, func(t *testing.T) {
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			started := make(chan struct{})
			old := http.DefaultClient
			t.Cleanup(func() { http.DefaultClient = old })
			http.DefaultClient = &http.Client{Transport: outboxDeadlineRoundTripper(func(r *http.Request) (*http.Response, error) {
				close(started)
				<-r.Context().Done()
				return nil, r.Context().Err()
			})}
			result := make(chan error, 1)
			go func() {
				ok, err := operation.invoke(ctx, &Server{ServiceToken: "fixture-service"}, "http://peer.invalid")
				if ok {
					result <- errors.New("canceled request reported delivery success")
					return
				}
				result <- err
			}()
			select {
			case <-started:
			case <-time.After(2 * time.Second):
				t.Fatal("request did not start")
			}
			cancel()
			select {
			case err := <-result:
				if !errors.Is(err, context.Canceled) {
					t.Fatal("caller cancellation was not propagated", err)
				}
			case <-time.After(2 * time.Second):
				t.Fatal("caller cancellation did not stop the request")
			}
		})
	}
}

func TestOutboxPeerResponseBodyRespectsCallerDeadline(t *testing.T) {
	for _, operation := range outboxDeadlineOperations() {
		t.Run(operation.name, func(t *testing.T) {
			stop := make(chan struct{})
			host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				io.WriteString(w, "{\"receipt_status\":")
				w.(http.Flusher).Flush()
				select {
				case <-r.Context().Done():
				case <-stop:
				}
			}))
			defer host.Close()
			defer close(stop)
			ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
			defer cancel()
			start := time.Now()
			ok, err := operation.invoke(ctx, &Server{ServiceToken: "fixture-service"}, host.URL)
			if ok || err == nil {
				t.Fatal("incomplete receipt reported delivery success")
			}
			if time.Since(start) > 2*time.Second {
				t.Fatal("response-body wait ignored the caller deadline")
			}
		})
	}
}
