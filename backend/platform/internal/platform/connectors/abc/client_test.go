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

func TestMapContextItemProjectsFlatA4ConfigForC2(t *testing.T) {
	ref := map[string]any{"asset_id": "order-asset", "mapping_id": "order-mapping", "revision": 6, "digest": "pinned"}
	item := abc.MapContextItem("order-asset", map[string]any{"execution": map[string]any{
		"status": "COMPATIBLE", "references": map[string]any{"config_ref": ref},
	}})
	got, err := json.Marshal(item["execution"].(map[string]any)["config_ref"])
	if err != nil || string(got) != `{"digest":"pinned","key":{"asset_id":"order-asset","mapping_id":"order-mapping"},"revision":6}` {
		t.Fatalf("unexpected C2 config: %s (%v)", got, err)
	}
	if ref["key"] != nil {
		t.Fatal("modified the original A4 reference")
	}
}

func TestDiscoverForwardsTagAndGovernanceView(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("tag") != "supply-chain-p2" || r.URL.Query().Get("view") != "GOVERNANCE" || r.URL.Query().Get("domain") != "supply-chain" {
			t.Errorf("unexpected discovery request: %s", r.URL)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"items": []map[string]any{{
				"asset_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "kind": "B2_TERM", "name": "库存",
				"domains": []string{"supply-chain"}, "tags": []string{"supply-chain-p2"},
			}},
			"next_after": nil,
		})
	}))
	defer srv.Close()
	items, next, err := (&abc.Client{BaseURL: srv.URL}).DiscoverFiltered(context.Background(), "", "supply-chain", "supply-chain-p2", "", "GOVERNANCE", "", 10)
	if err != nil || len(items) != 1 || next != "" {
		t.Fatal(err, items, next)
	}
	domains, _ := items[0]["domains"].([]any)
	if len(domains) != 1 || domains[0] != "supply-chain" {
		t.Fatalf("domains = %v", items[0]["domains"])
	}
}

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

func TestGetContextBundleUsesConsumerContractAndPreservesLimits(t *testing.T) {
	asset := strings.Repeat("a", 32)
	digest := strings.Repeat("b", 64)
	depth, includeRelated, units, relations, responseBytes, seconds := 0, false, 2, 4, 8192, 3
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || r.URL.Path != "/api/a4/context-bundle" ||
			r.Header.Get("Content-Type") != "application/json" ||
			r.Header.Get("Authorization") != "Bearer service-token" ||
			r.Header.Get("X-Delegation-Token") != "delegation" {
			t.Errorf("unexpected bundle request: %s %v", r.URL, r.Header)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var body struct {
			References []struct {
				AssetID string         `json:"asset_id"`
				Exact   map[string]any `json:"exact"`
				Steps   []string       `json:"steps"`
			} `json:"references"`
			Level  string `json:"level"`
			Depth  int    `json:"depth"`
			Budget struct {
				Units         int `json:"units"`
				Relations     int `json:"relations"`
				ResponseBytes int `json:"response_bytes"`
				Seconds       int `json:"seconds"`
			} `json:"budget"`
		}
		if json.NewDecoder(r.Body).Decode(&body) != nil || len(body.References) != 1 ||
			body.References[0].AssetID != asset || body.References[0].Exact["version"] != "v1" ||
			body.References[0].Exact["digest"] != digest || body.Level != "STANDARD" ||
			body.Depth != 0 || body.Budget.Units != 2 || body.Budget.Relations != 4 ||
			body.Budget.ResponseBytes != 8192 || body.Budget.Seconds != 3 {
			t.Error("bundle request did not follow consumer contract")
		}
		_, _ = w.Write([]byte(`{
			"contract_revision":"a4.context-bundle.consumer.v1","status":"OK","view":"CONSUMER",
			"level":"STANDARD","observed_at":"2026-12-06T06:00:00Z","depth":0,
			"primary":[{"asset_id":"` + asset + `","exact":{"version":"v1","digest":"` + digest + `","activation_revision":7}}],
			"contents":[{"reference":{"asset_id":"` + asset + `","exact":{"version":"v1","digest":"` + digest + `","activation_revision":7}},"roles":["PRIMARY"],"label":"model","untrusted":true,"asset_kind":"B1_MODEL","source":"B1/TTL","content":null}],
			"relations":[],"followup":[],"completeness":"LIMITED","limits":["DEPENDENCY_DEPTH"],
			"truncated":false,"warnings":["DEPENDENCY_DEPTH"]
		}`))
	}))
	defer srv.Close()
	bundle, err := (&abc.Client{
		BaseURL: srv.URL, Authorization: "Bearer service-token", Delegation: "delegation",
	}).GetContextBundle(context.Background(), abc.ContextBundleOptions{
		AssetID: asset,
		Exact:   json.RawMessage(`{"version":"v1","digest":"` + digest + `","activation_revision":7}`),
		Level:   "STANDARD", Depth: &depth, IncludeRelated: &includeRelated,
		Budget: &abc.ContextBundleBudget{
			Units: &units, Relations: &relations, ResponseBytes: &responseBytes, Seconds: &seconds,
		},
	})
	if err != nil || bundle.Completeness != "LIMITED" || bundle.Truncated ||
		len(bundle.Warnings) != 1 || bundle.Warnings[0] != "DEPENDENCY_DEPTH" {
		t.Fatalf("bundle=%+v err=%v", bundle, err)
	}
	if families := abc.ContextBundleFamilies(bundle); len(families) != 1 || families[0] != "B1" {
		t.Fatalf("families=%v", families)
	}
	if missing := abc.MissingContextFamilies(bundle); len(missing) != 3 ||
		strings.Join(missing, ",") != "B2,B3,C1" {
		t.Fatalf("missing=%v", missing)
	}
}

func TestGetContextBundleFailsClosedForBudgetVersionAndUpstreamErrors(t *testing.T) {
	asset := strings.Repeat("a", 32)
	for _, tc := range []struct {
		name       string
		status     int
		response   string
		wantCode   string
		wantRemote bool
	}{
		{"budget", http.StatusRequestEntityTooLarge, `{"error":{"code":"RESPONSE_LIMIT"}}`, "RESPONSE_LIMIT", true},
		{"version", http.StatusNotFound, `{"error":{"code":"ASSET_UNAVAILABLE"}}`, "ASSET_UNAVAILABLE", true},
		{"upstream", http.StatusServiceUnavailable, `{"error":{"code":"UNAVAILABLE"}}`, "UNAVAILABLE", true},
		{"contract mismatch", http.StatusOK, `{"contract_revision":"wrong","status":"OK","view":"CONSUMER","primary":[]}`, "", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(tc.status)
				_, _ = w.Write([]byte(tc.response))
			}))
			defer srv.Close()
			_, err := (&abc.Client{BaseURL: srv.URL}).GetContextBundle(context.Background(), abc.ContextBundleOptions{
				AssetID: asset, Level: "STANDARD",
			})
			if err == nil {
				t.Fatal("expected failure")
			}
			remote, ok := err.(*abc.RemoteError)
			if ok != tc.wantRemote || ok && remote.Code != tc.wantCode {
				t.Fatalf("error=%T %v, want remote=%v code=%q", err, err, tc.wantRemote, tc.wantCode)
			}
		})
	}
}

func TestContextBundleFamiliesExposeEveryB2B3AndC1Gap(t *testing.T) {
	for _, tc := range []struct {
		name    string
		kinds   []string
		present string
		missing string
	}{
		{
			name: "complete projection",
			kinds: []string{
				"B1_MODEL", "B2_METRIC", "B31_EXPERIENCE", "C1_RESOURCE",
			},
			present: "B1,B2,B3,C1",
			missing: "",
		},
		{
			name:    "metric-only projection",
			kinds:   []string{"B2_METRIC"},
			present: "B2",
			missing: "B1,B3,C1",
		},
		{
			name:    "model-only projection",
			kinds:   []string{"B1_MODEL"},
			present: "B1",
			missing: "B2,B3,C1",
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			contents := make([]map[string]any, 0, len(tc.kinds))
			for _, kind := range tc.kinds {
				contents = append(contents, map[string]any{"asset_kind": kind})
			}
			bundle := abc.ContextBundleResponse{Contents: contents}
			if got := strings.Join(abc.ContextBundleFamilies(bundle), ","); got != tc.present {
				t.Fatalf("families = %q, want %q", got, tc.present)
			}
			if got := strings.Join(abc.MissingContextFamilies(bundle), ","); got != tc.missing {
				t.Fatalf("missing = %q, want %q", got, tc.missing)
			}
		})
	}
}

func TestGetContextBundleMapsLocalResponseOverflowToResponseLimit(t *testing.T) {
	asset := strings.Repeat("a", 32)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_, _ = w.Write([]byte(strings.Repeat("x", 196609)))
	}))
	defer srv.Close()
	_, err := (&abc.Client{BaseURL: srv.URL}).GetContextBundle(context.Background(), abc.ContextBundleOptions{
		AssetID: asset, Level: "STANDARD",
	})
	remote, ok := err.(*abc.RemoteError)
	if !ok || remote.Status != http.StatusRequestEntityTooLarge || remote.Code != "RESPONSE_LIMIT" {
		t.Fatalf("error=%T %v, want local RESPONSE_LIMIT", err, err)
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
		query := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("query")))
		item := map[string]any{"asset_id": "supply-chain-model", "name": "供应链本体"}
		items := []map[string]any{}
		if query == "" || strings.Contains(strings.ToLower(item["asset_id"].(string)), query) || strings.Contains(item["name"].(string), query) {
			items = append(items, item)
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"items":      items,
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

func TestDiscoverFilteredForwardsQueryAndKeepsA4AliasHit(t *testing.T) {
	var gotQuery string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		gotQuery = r.URL.Query().Get("query")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"items": []map[string]any{{
				"asset_id": "term-stock", "name": "库存即时可用量", "summary": "按工厂和物料查看",
				"aliases": []string{"可用库存"},
			}},
			"next_after": nil,
		})
	}))
	defer srv.Close()
	items, _, err := (&abc.Client{BaseURL: srv.URL}).DiscoverFiltered(context.Background(), "可用库存", "supply-chain", "supply-chain-p2", "B2_TERM", "CONSUMER", "", 10)
	if err != nil || gotQuery != "可用库存" || len(items) != 1 || items[0]["asset_id"] != "term-stock" {
		t.Fatalf("query=%q items=%v err=%v", gotQuery, items, err)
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
