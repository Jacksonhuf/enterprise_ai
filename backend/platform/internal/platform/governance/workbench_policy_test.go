package governance

import "testing"

func TestWorkbenchPolicy(t *testing.T) {
	for name, actions := range workbenchBundles {
		for _, a := range actions {
			if !ValidWorkbenchGrant(a, "*") {
				t.Errorf("%s contains invalid action %s", name, a)
			}
		}
	}
	cases := []struct {
		action         string
		granted, scope []string
		want           bool
	}{
		{"draft.publish", nil, []string{"tenant/1"}, false},
		{"draft.save", nil, []string{"tenant/1"}, true},
		{"draft.create", []string{"domain/a"}, []string{"tenant/1", "domain/a", "kind/B2_TERM"}, true},
		{"b1.read", []string{"b1/model/d/m"}, []string{"b1/model/d/m/version/1"}, true},
		{"b1.read", []string{"b1/model/d/m"}, []string{"b1/model/d/m", "b1/model/d/n"}, false},
		{"b2.review", []string{"b2/metric/x/version/2"}, []string{"b2/metric/x", "b2/metric/x/version/2", "b2/domain/d"}, true},
		{"b2.review", []string{"b2/metric/x/version/2"}, []string{"b2/metric/x", "b2/metric/x/version/3"}, false},
		{"c1.credential.use", []string{"*"}, []string{"c1/credential/c", "c1/endpoint/e"}, false},
		{"c1.credential.use", []string{"c1/credential/c"}, []string{"c1/credential/c", "c1/endpoint/e"}, false},
		{"c1.credential.use", []string{"c1/credential/c", "c1/endpoint/e"}, []string{"tenant/1", "c1/credential/c", "c1/endpoint/e"}, true},
		{"c2.fact.read", []string{"north"}, []string{"north", "south"}, false},
		{"c2.fact.read", []string{"north"}, []string{"north"}, true},
		{"c2.fact.read", []string{"north", "c2/plan/*"}, []string{"north", "c2/plan/p/version/1"}, true},
		{"c2.fact.read", []string{"north", "c2/plan/*"}, []string{"south", "c2/plan/p/version/1"}, false},
		{"c2.fact.read", []string{"c2/plan/*"}, []string{"c2/plan/p/version/1"}, false},
		{"c2.result.read", []string{"north", "b2/metric/*"}, []string{"north", "b2/metric/m/version/1"}, true},
		{"unknown", []string{"*"}, []string{"x"}, false},
	}
	for _, c := range cases {
		if got := WorkbenchPermits(c.action, c.granted, c.scope); got != c.want {
			t.Errorf("%s %v %v = %v", c.action, c.granted, c.scope, got)
		}
	}
}
