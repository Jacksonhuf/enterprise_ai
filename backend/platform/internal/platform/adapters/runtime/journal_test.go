package runtime

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"

	agentloop "github.com/Tencent/WeKnora/internal/platform/agent"
	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/connectors/cognitive"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type journalTransport func(*http.Request) (*http.Response, error)

func (f journalTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestServiceJournalPrecedesDispatchAndCacheDoesNotAppend(t *testing.T) {
	var records []app.ToolCallReceipt
	var calls atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		if len(records) != 1 || records[0].State != "STARTED" || records[0].IdempotencyKey != r.Header.Get("Idempotency-Key") {
			t.Error("dispatch lacks saved receipt")
		}
		fmt.Fprint(w, `{"status":"SUCCESS","result":{"summary":"ok"},"step_executions":[{"execution_id":"exec-1"}]}`)
	}))
	defer host.Close()
	tool := &serviceTool{request: runtimeRequest(t), client: &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")}, authorize: func(governance.Principal, string, string, string) bool { return true }, cache: map[string]json.RawMessage{}, resources: map[string]ResourceCheck{}, recordCall: func(_ context.Context, r app.ToolCallReceipt) error { records = append(records, r); return nil }}
	args := json.RawMessage(`{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`)
	ctx := agentloop.WithToolCall(context.Background(), agentloop.ToolCall{ID: "model-tool-call-1"})
	if _, err := tool.Execute(ctx, args); err != nil {
		t.Fatal(err)
	}
	if _, err := tool.Execute(ctx, args); err != nil {
		t.Fatal(err)
	}
	if calls.Load() != 1 || tool.receiptCalls != 1 || len(records) != 2 || records[0].ID != "model-tool-call-1" || records[1].State != "RESPONSE_RECEIVED" || records[0].RequestDigest != records[1].RequestDigest || records[0].ID != records[1].ID {
		t.Fatalf("invalid journal: %+v", records)
	}
}

func TestServiceJournalFailureStopsFurtherDispatch(t *testing.T) {
	for _, phase := range []string{"before", "after", "network"} {
		t.Run(phase, func(t *testing.T) {
			var records []app.ToolCallReceipt
			var calls atomic.Int32
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				fmt.Fprint(w, `{"status":"SUCCESS","step_executions":[{"execution_id":"exec-1"}]}`)
			}))
			defer host.Close()
			client := &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key"), HTTP: &http.Client{Transport: journalTransport(func(r *http.Request) (*http.Response, error) {
				calls.Add(1)
				if phase == "network" {
					cancel()
					return nil, errors.New("response lost")
				}
				return http.DefaultTransport.RoundTrip(r)
			})}}
			tool := &serviceTool{request: runtimeRequest(t), client: client, authorize: func(governance.Principal, string, string, string) bool { return true }, cache: map[string]json.RawMessage{}, resources: map[string]ResourceCheck{}, recordCall: func(saved context.Context, r app.ToolCallReceipt) error {
				if r.State != "STARTED" && saved.Err() != nil {
					t.Error("outcome persistence reused canceled context")
				}
				records = append(records, r)
				if phase == "before" || phase == "after" && r.State == "RESPONSE_RECEIVED" {
					return errors.New("journal write failed")
				}
				return nil
			}}
			args := json.RawMessage(`{"service_id":"replenishment-gap","arguments":{"order_id":"SO1002","target_quantity":350}}`)
			if _, err := tool.Execute(ctx, args); err == nil {
				t.Fatal("uncertain call accepted")
			}
			if _, err := tool.Execute(context.Background(), args); err == nil {
				t.Fatal("failed run accepted another call")
			}
			want := int32(1)
			if phase == "before" {
				want = 0
			}
			if calls.Load() != want {
				t.Fatalf("dispatch=%d want=%d", calls.Load(), want)
			}
			if len(records) == 0 || phase == "network" && records[len(records)-1].State != "UNCERTAIN" {
				t.Fatal(records)
			}
		})
	}
}

func TestServiceJournalRecordsDeterministicRejection(t *testing.T) {
	var records []app.ToolCallReceipt
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadRequest)
		fmt.Fprint(w, `{"error":{"code":"INVALID_REQUEST","message":"unsupported order"}}`)
	}))
	defer host.Close()
	tool := &serviceTool{
		request: runtimeRequest(t),
		client:  &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")},
		authorize: func(governance.Principal, string, string, string) bool {
			return true
		},
		cache:     map[string]json.RawMessage{},
		resources: map[string]ResourceCheck{},
		recordCall: func(_ context.Context, record app.ToolCallReceipt) error {
			records = append(records, record)
			return nil
		},
	}
	args := json.RawMessage(`{"service_id":"replenishment-gap","arguments":{"order_id":"SO1003","target_quantity":500}}`)
	ctx := agentloop.WithToolCall(context.Background(), agentloop.ToolCall{ID: "rejected-call"})
	if _, err := tool.Execute(ctx, args); err == nil {
		t.Fatal("deterministic rejection was accepted")
	}
	if len(records) != 2 {
		t.Fatalf("journal records=%d", len(records))
	}
	rejected := records[1]
	if rejected.State != "REJECTED" || rejected.ResponseStatus != http.StatusBadRequest ||
		rejected.ErrorCode != "INVALID_REQUEST" || rejected.ID != "rejected-call" {
		t.Fatalf("invalid rejection journal: %+v", rejected)
	}
}

func TestMetricExecutionIsJournaledAfterReadOnlyContext(t *testing.T) {
	var records []app.ToolCallReceipt
	var executions atomic.Int32
	host := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/internal/v1/assets/context" {
			fmt.Fprint(w, `{"context_receipt":"receipt","items":[{"asset_id":"chip-gap-metric","resolved_version":"v1","execution_readiness":"READY"}]}`)
			return
		}
		executions.Add(1)
		if len(records) != 1 || records[0].State != "STARTED" || records[0].Operation != "DIRECT_EXECUTION" {
			t.Error("metric not journaled before dispatch")
		}
		fmt.Fprint(w, `{"status":"SUCCESS","execution_id":"metric-1","result":{"gap":12}}`)
	}))
	defer host.Close()
	request := runtimeRequest(t)
	request.Release.Config.CapabilityRefs.AssetRefs = []app.AssetRef{{AssetID: "chip-gap-metric"}}
	run := &serviceTool{request: request, client: &cognitive.Client{BaseURL: host.URL, ServiceToken: "fixture-service", SigningKey: []byte("fixture-key")}, authorize: func(governance.Principal, string, string, string) bool { return true }, recordCall: func(_ context.Context, r app.ToolCallReceipt) error { records = append(records, r); return nil }}
	tool := &assetTool{kind: "cognitive_execute", run: run}
	if _, err := tool.Execute(context.Background(), json.RawMessage(`{"asset_id":"chip-gap-metric","parameters":{"order_id":"SO1002","target_quantity":350}}`)); err != nil {
		t.Fatal(err)
	}
	if executions.Load() != 1 || len(records) != 2 || records[1].State != "RESPONSE_RECEIVED" || records[1].ResourceID != "chip-gap-metric" {
		t.Fatal(records)
	}
}
