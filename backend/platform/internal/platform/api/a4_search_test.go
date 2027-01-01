package api_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strconv"
	"strings"
	"testing"
)

func TestAssetSelectorPagesSearchAndFiltersGovernance(t *testing.T) {
	const total = 45
	sig := strings.Repeat("a", 64)
	a4 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		limit, _ := strconv.Atoi(q.Get("limit"))
		start := 0
		if q.Get("query") == "huge" {
			w.WriteHeader(503)
			fmt.Fprint(w, `{"error":{"code":"RESPONSE_LIMIT"}}`)
			return
		}
		search := q.Get("query") != ""
		if search && (q.Get("view") == "GOVERNANCE" || q.Get("after") != "") {
			w.WriteHeader(400)
			fmt.Fprint(w, `{"error":{"code":"INVALID_REQUEST"}}`)
			return
		}
		if c := q.Get("cursor"); c != "" {
			start, _ = strconv.Atoi(strings.Split(c, ".")[0])
		}
		if a := q.Get("after"); a != "" {
			n, _ := strconv.Atoi(a)
			start = n + 1
		}
		end := min(start+limit, total)
		items := []map[string]any{}
		for i := start; i < end; i++ {
			items = append(items, map[string]any{"asset_id": fmt.Sprintf("%032d", i), "kind": "B2_TERM", "name": fmt.Sprintf("库存%02d", i), "tags": []string{"p2"}})
		}
		out := map[string]any{"items": items, "next_after": nil}
		if end < total && search {
			out["next_cursor"] = fmt.Sprintf("%d.%s", end, sig)
		} else if end < total {
			out["next_after"] = fmt.Sprintf("%032d", end-1)
		}
		json.NewEncoder(w).Encode(out)
	}))
	defer a4.Close()
	f := setup(t)
	f.server.ABCBaseURL = a4.URL
	collect := func(params string) (int, map[string]any) {
		count, cursor := 0, ""
		for {
			path := "/api/v1/cognitive/selectors/assets?limit=20&" + params
			if cursor != "" {
				path += "&cursor=" + url.QueryEscape(cursor)
			}
			out := decode(t, f.request("demo-admin", "GET", path, nil, 200))
			count += len(out["items"].([]any))
			next, _ := out["next_cursor"].(string)
			if next == "" {
				return count, out
			}
			cursor = next
		}
	}
	if n, _ := collect("query=" + url.QueryEscape("库存")); n != total {
		t.Fatalf("search returned %d", n)
	}
	if n, out := collect("view=GOVERNANCE&query=p2"); n != total || out["search_mode"] != "LOCAL" {
		t.Fatalf("governance search returned %d %v", n, out)
	}
	if n, _ := collect("view=GOVERNANCE&query=" + url.QueryEscape("库存4")); n != 5 {
		t.Fatalf("governance filter returned %d", n)
	}
	f.request("demo-admin", "GET", "/api/v1/cognitive/selectors/assets?query=huge", nil, 413)
}
