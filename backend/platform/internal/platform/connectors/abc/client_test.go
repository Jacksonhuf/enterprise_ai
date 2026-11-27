package abc_test

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/Tencent/WeKnora/internal/platform/connectors/abc"
)

func TestDiscoverMapsA4Items(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/assets" || r.URL.Query().Get("domain") != "supply" {
			t.Errorf("unexpected discovery request: %s", r.URL)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"items": []map[string]any{{
				"asset_id": "supply-chain-model",
				"kind":     "B1_MODEL",
				"name":     "供应链本体",
				"status":   "EFFECTIVE",
				"domains":  []string{"supply"},
				"lifecycle_revision": int64(9007199254740993),
			}},
			"next_after": "supply-chain-model",
		})
	}))
	defer srv.Close()
	items, next, err := (&abc.Client{BaseURL: srv.URL}).Discover(context.Background(), "", "supply", "", 10)
	if err != nil || len(items) != 1 || next != "supply-chain-model" {
		t.Fatal(err, items, next)
	}
	if items[0]["asset_id"] != "supply-chain-model" || items[0]["data_source"] != "ABC_A4" {
		t.Fatal(items[0])
	}
	if items[0]["effective_version"] != "r9007199254740993" ||
		items[0]["lifecycle_revision"] != json.Number("9007199254740993") {
		t.Fatalf("discovery must preserve the exact lifecycle revision: %v", items[0])
	}
}

func TestGetContextMapsExecution(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{
			"level": "EXECUTION_CONTEXT",
			"asset": map[string]any{"asset_id": "m1", "version": map[string]any{"package_version": "1.0.0"}},
			"execution": map[string]any{
				"status": "COMPATIBLE",
				"references": []map[string]any{{"dependency": "be08.query", "evidence_id": "ev-1"}},
			},
		})
	}))
	defer srv.Close()
	out, err := (&abc.Client{BaseURL: srv.URL}).GetContext(context.Background(), "m1", "EXECUTION_CONTEXT")
	if err != nil || out["execution_readiness"] != "READY" || out["evidence_id"] != "ev-1" {
		t.Fatal(err, out)
	}
}

func TestDiscoverSearchesAssetIDAndKeepsCursor(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if got := r.URL.Query().Get("after"); got != "previous-page" {
			t.Errorf("after = %q, want previous-page", got)
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"items": []map[string]any{{
				"asset_id": "supply-chain-model", "name": "供应链本体",
			}},
			"next_after": "supply-chain-model",
		})
	}))
	defer srv.Close()

	client := &abc.Client{BaseURL: srv.URL}
	for _, tc := range []struct {
		query string
		count int
	}{
		{"  SUPPLY-CHAIN-MODEL  ", 1},
		{"供应链", 1},
		{"missing", 0},
	} {
		t.Run(tc.query, func(t *testing.T) {
			items, next, err := client.Discover(context.Background(), tc.query, "supply", "previous-page", 10)
			if err != nil || len(items) != tc.count || next != "supply-chain-model" {
				t.Fatalf("items=%v next=%q err=%v", items, next, err)
			}
		})
	}
}


func TestDiscoverRequiresA4CursorType(t *testing.T) {
	for _, tc := range []struct {
		name    string
		cursor  string
		next    string
		wantErr bool
	}{
		{name: "string", cursor: `"asset-2"`, next: "asset-2"},
		{name: "terminal", cursor: "null"},
		{name: "number", cursor: "42", wantErr: true},
		{name: "object", cursor: `{"after":"asset-2"}`, wantErr: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				_ = json.NewEncoder(w).Encode(map[string]any{
					"items":      []any{},
					"next_after": json.RawMessage(tc.cursor),
				})
			}))
			defer srv.Close()
			items, next, err := (&abc.Client{BaseURL: srv.URL}).Discover(context.Background(), "", "", "", 10)
			if (err != nil) != tc.wantErr || len(items) != 0 || next != tc.next {
				t.Fatalf("items=%v next=%q err=%v", items, next, err)
			}
		})
	}
}
