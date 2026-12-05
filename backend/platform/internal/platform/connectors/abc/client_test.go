package abc_test

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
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
				"asset_id":           "supply-chain-model",
				"kind":               "B1_MODEL",
				"name":               "供应链本体",
				"status":             "EFFECTIVE",
				"domains":            []string{"supply"},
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

func TestDiscoverCatalogPreservesSearchSemanticsAndCursor(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/assets" || r.URL.Query().Get("query") != "warehouse risk" ||
			r.URL.Query().Get("clues") != `["warehouse","risk"]` ||
			r.URL.Query().Get("cursor") != "1.deadbeef" ||
			r.URL.Query().Get("include_related") != "false" {
			t.Errorf("unexpected discovery request: %s", r.URL)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"items": []map[string]any{{
				"asset_id": "asset-search", "kind": "B2_METRIC", "name": "仓库风险",
				"status": "EFFECTIVE", "lifecycle_revision": 7,
				"score": 110, "match_kind": "DIRECT",
				"exact_reference": map[string]any{"version": "1.0.0"},
				"matches": []map[string]any{{
					"score": 110, "evidence": []map[string]any{{"clue": "warehouse", "match": "EXACT"}},
				}},
			}},
			"next_cursor": "2.cafebabe", "status": "MATCHES", "ambiguous": true,
			"completeness": "COMPLETE", "evidence_completeness": "LIMITED",
		})
	}))
	defer srv.Close()
	includeRelated := false
	page, err := (&abc.Client{BaseURL: srv.URL}).DiscoverCatalog(context.Background(), abc.DiscoverOptions{
		Query: "warehouse risk", Clues: []string{"warehouse", "risk"},
		Cursor: "1.deadbeef", IncludeRelated: &includeRelated, Limit: 10,
	})
	if err != nil || len(page.Items) != 1 || page.NextCursor != "2.cafebabe" ||
		page.Status != "MATCHES" || !page.Ambiguous || page.EvidenceCompleteness != "LIMITED" {
		t.Fatalf("page=%+v err=%v", page, err)
	}
	if page.Items[0]["asset_type"] != "METRIC" || page.Items[0]["match_kind"] != "DIRECT" ||
		page.Items[0]["exact_reference"] == nil || page.Items[0]["matches"] == nil {
		t.Fatalf("search semantics were not preserved: %v", page.Items[0])
	}
}

func TestGetContextMapsExecution(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{
			"level": "EXECUTION_CONTEXT",
			"asset": map[string]any{"asset_id": "m1", "version": map[string]any{"package_version": "1.0.0"}},
			"execution": map[string]any{
				"status":     "COMPATIBLE",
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

func TestGetContextMapsRealA4FieldsAndPreservesRevision(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/a4/assets/asset-real/context" || r.URL.Query().Get("level") != "STANDARD" {
			t.Errorf("unexpected context request: %s", r.URL)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"level": "STANDARD",
			"asset": map[string]any{
				"asset_id": "asset-real",
				"version": map[string]any{
					"package_version":     "v1",
					"activation_revision": int64(9007199254740993),
				},
			},
			"professional": map[string]any{
				"model_label":    "Offline orders",
				"package_digest": "ac677fe61ef74864b7aac954773d5a28fbe00ac09c13f6b35b038213fe7005ff",
			},
			"exact_reference": map[string]any{
				"version":             "v1",
				"digest":              "ac677fe61ef74864b7aac954773d5a28fbe00ac09c13f6b35b038213fe7005ff",
				"activation_revision": int64(9007199254740993),
			},
		})
	}))
	defer srv.Close()

	out, err := (&abc.Client{BaseURL: srv.URL}).GetContext(context.Background(), "asset-real", "STANDARD")
	if err != nil {
		t.Fatal(err)
	}
	if out["mapping_version"] != "Offline orders" {
		t.Fatalf("mapping_version=%v want Offline orders", out["mapping_version"])
	}
	if out["package_digest"] != "ac677fe61ef74864b7aac954773d5a28fbe00ac09c13f6b35b038213fe7005ff" {
		t.Fatalf("package_digest=%v", out["package_digest"])
	}
	if out["resolved_version"] != "v1" {
		t.Fatalf("resolved_version=%v", out["resolved_version"])
	}
	if out["activation_revision"] != json.Number("9007199254740993") {
		t.Fatalf("activation_revision=%T %v", out["activation_revision"], out["activation_revision"])
	}
	exact, ok := out["exact_reference"].(map[string]any)
	if !ok || exact["activation_revision"] != json.Number("9007199254740993") {
		t.Fatalf("exact_reference=%v", out["exact_reference"])
	}
	items := out["items"].([]map[string]any)
	if items[0]["activation_revision"] != json.Number("9007199254740993") {
		t.Fatalf("item activation_revision=%v", items[0])
	}
}

func TestGetContextRejectsOversizedOrTrailingJSON(t *testing.T) {
	t.Run("oversized", func(t *testing.T) {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			_, _ = w.Write([]byte(`{"level":"SUMMARY","pad":"` + strings.Repeat("a", 1<<20+32) + `"}`))
		}))
		defer srv.Close()
		if _, err := (&abc.Client{BaseURL: srv.URL}).GetContext(context.Background(), "m1", "SUMMARY"); err == nil {
			t.Fatal("expected oversized response error")
		}
	})
	t.Run("trailing_json", func(t *testing.T) {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			_, _ = w.Write([]byte(`{"level":"SUMMARY","asset":{"asset_id":"m1"}}{"extra":true}`))
		}))
		defer srv.Close()
		if _, err := (&abc.Client{BaseURL: srv.URL}).GetContext(context.Background(), "m1", "SUMMARY"); err == nil {
			t.Fatal("expected trailing JSON token error")
		}
	})
}

func TestDiscoverDoesNotForwardBearerThroughRedirects(t *testing.T) {
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		t.Error("A4 redirect target must not be contacted")
		w.WriteHeader(http.StatusOK)
	}))
	defer target.Close()
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer fixture-caller" {
			t.Error("configured A4 origin did not receive caller credentials")
		}
		http.Redirect(w, r, target.URL, http.StatusTemporaryRedirect)
	}))
	defer a4.Close()
	client := &abc.Client{BaseURL: a4.URL, Authorization: "Bearer fixture-caller"}
	_, _, err := client.Discover(context.Background(), "", "", "", 20)
	remote, ok := err.(*abc.RemoteError)
	if !ok || remote.Status != http.StatusTemporaryRedirect {
		t.Fatalf("expected redirect rejection, got %v", err)
	}
}

func TestA4RequestsCarryServiceDelegationHeaders(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer service-token" ||
			r.Header.Get("X-Delegation-Token") != "signed-delegation" ||
			r.Header.Get("X-Request-ID") != "request-fixture" {
			t.Errorf("missing trusted A4 headers: %v", r.Header)
		}
		_, _ = w.Write([]byte(`{"items":[],"next_after":null}`))
	}))
	defer srv.Close()
	client := &abc.Client{
		BaseURL: srv.URL, Authorization: "Bearer service-token",
		Delegation: "signed-delegation", RequestID: "request-fixture",
	}
	if _, _, err := client.Discover(context.Background(), "", "", "", 10); err != nil {
		t.Fatal(err)
	}
}
