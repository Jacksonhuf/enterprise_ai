package api_test

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"reflect"
	"strings"
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
	"github.com/Tencent/WeKnora/internal/platform/governance"
)

type lookupTransport func(*http.Request) (*http.Response, error)

func (f lookupTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func uncertainModelLookup(t *testing.T) (*fixture, *lostServiceResponse, string) {
	t.Helper()
	f, loss, _ := recoveryFixture(t, false, false)
	configureJournalModel(t, f)
	id := f.session()
	f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002"}, 503)
	return f, loss, id
}

func TestToolLookupRejectsRevocationBeforeAndAfterIO(t *testing.T) {
	for _, during := range []bool{false, true} {
		t.Run(fmt.Sprint(during), func(t *testing.T) {
			f, loss, id := uncertainModelLookup(t)
			revoke := func() {
				err := f.store.Update(func(st *app.State) error {
					for i, g := range st.Grants {
						if g.Action == "service.invoke" {
							st.Grants[i].Active = false
						}
					}
					return nil
				})
				if err != nil {
					t.Fatal(err)
				}
			}
			if during {
				loss.afterLookup = revoke
			} else {
				revoke()
			}
			f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/tool-executions/lookup", map[string]any{}, 403)
			want := int64(0)
			if during {
				want = 1
			}
			if loss.lookupCalls.Load() != want || len(f.store.Read().Sessions[id].Messages) != 0 {
				t.Fatal("revoked lookup leaked or saved results")
			}
		})
	}
}

func TestToolLookupRejectsChangedTurnAndInvalidProviderResponse(t *testing.T) {
	for _, mode := range []string{"changed", "wrong_operation", "bad_state", "bad_json"} {
		t.Run(mode, func(t *testing.T) {
			f, loss, id := uncertainModelLookup(t)
			status := 502
			if mode == "changed" {
				status = 409
				loss.afterLookup = func() {
					if err := f.store.Update(func(st *app.State) error {
						v := st.Sessions[id]
						v.ActiveTurnID = "other-turn"
						st.Sessions[id] = v
						return nil
					}); err != nil {
						t.Error(err)
					}
				}
			} else {
				body := `{"operation":"SERVICE_EXECUTION","state":"RUNNING"}`
				if mode == "wrong_operation" {
					body = `{"operation":"DIRECT_EXECUTION","state":"COMPLETED"}`
				}
				if mode == "bad_json" {
					status = 503
					body = `{`
				}
				f.client.HTTP.Transport = lookupTransport(func(r *http.Request) (*http.Response, error) {
					if r.URL.Path != "/internal/v1/execution-requests/lookup" {
						return loss.RoundTrip(r)
					}
					return &http.Response{StatusCode: 200, Header: make(http.Header), Body: io.NopCloser(strings.NewReader(body)), Request: r}, nil
				})
			}
			f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/tool-executions/lookup", map[string]any{}, status)
			if loss.serviceCalls.Load() != 1 || len(f.store.Read().Sessions[id].Messages) != 0 {
				t.Fatal("lookup replayed a tool or committed a message")
			}
		})
	}
}

func TestToolLookupPreflightsAllReceipts(t *testing.T) {
	for _, mode := range []string{"duplicate", "digest", "operation", "turn", "release", "missing", "later_revoked"} {
		t.Run(mode, func(t *testing.T) {
			f, loss, id := uncertainModelLookup(t)
			status := 409
			if err := f.store.Update(func(st *app.State) error {
				v := st.Sessions[id]
				p := v.PendingToolTurn
				switch mode {
				case "duplicate":
					p.Calls = append(p.Calls, p.Calls[0])
				case "digest":
					p.Calls[0].RequestDigest = "invalid"
				case "operation":
					p.Calls[0].Operation = "DIRECT_EXECUTION"
				case "turn":
					p.TurnID = "other"
				case "release":
					p.ReleaseID = "missing-release"
				case "missing":
					v.PendingToolTurn = nil
				case "later_revoked":
					call := p.Calls[0]
					call.ID = "other-key"
					call.IdempotencyKey = call.ID
					call.ResourceID = "ungranted-service"
					p.Calls = append(p.Calls, call)
					status = 403
				}
				st.Sessions[id] = v
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			f.request("demo-user", "POST", "/api/v1/sessions/"+id+"/tool-executions/lookup", map[string]any{}, status)
			if loss.lookupCalls.Load() != 0 {
				t.Fatal("invalid receipt reached provider")
			}
		})
	}
}

func TestToolLookupDirectAndServiceUseOriginalBindings(t *testing.T) {
	for _, realDE := range []bool{false, true} {
		t.Run(fmt.Sprint(realDE), func(t *testing.T) {
			f, loss, restart := recoveryFixture(t, realDE, true)
			configureJournalModel(t, f)
			id := f.session()
			f.request("demo-user", "POST", "/api/v1/agent-chat/"+id, map[string]string{"query": "核查SO1002"}, 503)
			v := f.store.Read().Sessions[id]
			p, _ := governance.DemoIdentity("demo-user")
			p.ApplicationID = v.AppID
			p.ReleaseID = v.PendingToolTurn.ReleaseID
			p.TurnID = v.ActiveTurnID
			p.Purpose = "application_turn"
			raw, err := f.client.Do(context.Background(), p, "POST", "/internal/v1/assets/context", map[string]any{"asset_refs": []app.AssetRef{{AssetID: "chip-gap-metric"}}, "level": "EXECUTION_CONTEXT"}, "")
			if err != nil {
				t.Fatal(err)
			}
			body := map[string]any{"capability_type": "BASIC_METRIC", "target": map[string]string{"asset_id": "chip-gap-metric"}, "payload": map[string]any{"parameters": map[string]any{"order_id": "SO1002", "target_quantity": 350}}, "preconditions": map[string]any{"context_receipt": decode(t, raw)["context_receipt"]}, "correlation_context": map[string]string{"turn_id": p.TurnID, "application_release_id": p.ReleaseID, "assistant_message_id": v.PendingToolTurn.AssistantMessageID, "tool_call_id": "metric-checkpoint"}}
			if realDE {
				// The rules fixture supports BASIC_RULE; BASIC_METRIC requires an integrated C2 provider.
				body["capability_type"] = "BASIC_RULE"
				body["payload"] = map[string]any{"rule_ref": "rule.fg.so1002_replenishment", "inputs": map[string]any{"order_id": "SO1002", "target_quantity": 350}}
			}
			if _, err = f.client.Do(context.Background(), p, "POST", "/internal/v1/executions", body, "metric-checkpoint"); err != nil {
				t.Fatal(err)
			}
			encoded, _ := json.Marshal(body)
			metric := app.ToolCallReceipt{ID: "metric-checkpoint", IdempotencyKey: "metric-checkpoint", Operation: "DIRECT_EXECUTION", RequestDigest: fmt.Sprintf("sha256:%x", sha256.Sum256(encoded)), ResourceType: "ASSET", ResourceID: "chip-gap-metric", State: "RESPONSE_RECEIVED"}
			// Seed two persisted receipts to exercise lookup independently of the engine's stop-on-uncertainty rule.
			if err = f.store.Update(func(st *app.State) error {
				v := st.Sessions[id]
				v.PendingToolTurn.Calls = append([]app.ToolCallReceipt{metric}, v.PendingToolTurn.Calls...)
				st.Sessions[id] = v
				return nil
			}); err != nil {
				t.Fatal(err)
			}
			restart()
			before := f.store.Read()
			path := "/api/v1/sessions/" + id + "/tool-executions/lookup"
			out := decode(t, f.request("demo-user", "POST", path, map[string]any{}, 200))
			calls := out["calls"].([]any)
			if len(calls) != 2 || calls[0].(map[string]any)["operation"] != "DIRECT_EXECUTION" || calls[1].(map[string]any)["operation"] != "SERVICE_EXECUTION" {
				t.Fatal(out)
			}
			for _, c := range calls {
				if c.(map[string]any)["execution_state"] != "COMPLETED" {
					t.Fatal(out)
				}
			}
			after := f.store.Read()
			if !reflect.DeepEqual(before.Sessions[id], after.Sessions[id]) || len(before.Usage) != len(after.Usage) || loss.serviceCalls.Load() != 1 || loss.lookupCalls.Load() != 2 {
				t.Fatal("lookup changed business state")
			}
			f.request("demo-admin", "DELETE", "/api/v1/cognitive/governance/grants/grant-metric-context", nil, 200)
			f.request("demo-user", "POST", path, map[string]any{}, 403)
			if loss.lookupCalls.Load() != 2 {
				t.Fatal("metric context revoke did not block lookup")
			}
		})
	}
}
