package applications

import (
	"bytes"
	"encoding/json"
	"errors"
	"sort"
)

type outboxLayoutRow struct {
	OutboxID      string          `json:"outbox_id"`
	TenantID      string          `json:"tenant_id"`
	Ordinal       uint64          `json:"ordinal"`
	Kind          string          `json:"kind"`
	TargetPath    string          `json:"target_path"`
	RefEventID    string          `json:"ref_event_id"`
	Status        string          `json:"status"`
	Attempts      int             `json:"attempts"`
	NextAttemptAt string          `json:"next_attempt_at"`
	CreatedAt     string          `json:"created_at"`
	Payload       json.RawMessage `json:"payload_raw"`
}

type outboxLayout struct {
	Root       json.RawMessage `json:"root_payload"`
	Outbox     []outboxLayoutRow
	OutboxKind string
}

func splitOutboxLayout(root []byte) (outboxLayout, error) {
	var layout outboxLayout
	var object map[string]json.RawMessage
	if json.Unmarshal(root, &object) != nil || object == nil {
		return layout, errors.New("outbox layout root invalid")
	}
	for _, key := range []string{"apps", "checks", "grants", "sessions", "settings", "setting_revisions", "exceptions", "usage"} {
		if _, ok := object[key]; ok {
			return layout, errors.New("outbox layout requires schema8 root")
		}
	}
	layout.OutboxKind = "absent"
	if value, ok := object["outbox"]; ok {
		layout.OutboxKind = "array"
		if bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			layout.OutboxKind = "null"
		} else {
			var items []json.RawMessage
			if json.Unmarshal(value, &items) != nil {
				return layout, errors.New("outbox layout outbox must be an array")
			}
			for i, raw := range items {
				var entry OutboxEntry
				if json.Unmarshal(raw, &entry) != nil {
					return layout, errors.New("outbox layout item invalid")
				}
				if !applicationPlanID(entry.ID, 512) || !applicationPlanID(entry.TenantID, 64) {
					return layout, errors.New("outbox layout identity invalid")
				}
				layout.Outbox = append(layout.Outbox, outboxLayoutRow{
					OutboxID: entry.ID, TenantID: entry.TenantID, Ordinal: uint64(i) + 1,
					Kind: entry.Kind, TargetPath: entry.TargetPath, RefEventID: entry.RefEventID,
					Status: entry.Status, Attempts: entry.Attempts, NextAttemptAt: entry.NextAttemptAt,
					CreatedAt: entry.CreatedAt, Payload: append(json.RawMessage(nil), raw...),
				})
			}
		}
	}
	delete(object, "outbox")
	var err error
	layout.Root, err = json.Marshal(object)
	return layout, err
}

func joinOutboxLayout(layout outboxLayout) ([]byte, error) {
	var root map[string]json.RawMessage
	if json.Unmarshal(layout.Root, &root) != nil || root == nil {
		return nil, errors.New("invalid outbox root envelope")
	}
	if _, ok := root["outbox"]; ok {
		return nil, errors.New("duplicate outbox root authority")
	}
	rows := append([]outboxLayoutRow(nil), layout.Outbox...)
	sort.SliceStable(rows, func(i, j int) bool { return rows[i].Ordinal < rows[j].Ordinal })
	items := make([]json.RawMessage, 0, len(rows))
	seen := map[string]bool{}
	for _, row := range rows {
		if seen[row.OutboxID] {
			return nil, errors.New("duplicate outbox layout row")
		}
		var entry OutboxEntry
		if json.Unmarshal(row.Payload, &entry) != nil {
			return nil, errors.New("outbox projection does not match envelope")
		}
		if entry.ID != row.OutboxID || entry.TenantID != row.TenantID {
			return nil, errors.New("outbox projection identity mismatch")
		}
		seen[row.OutboxID] = true
		items = append(items, row.Payload)
	}
	switch layout.OutboxKind {
	case "absent", "null":
		if len(items) != 0 {
			return nil, errors.New("non-array outbox container contains records")
		}
		if layout.OutboxKind == "null" {
			root["outbox"] = json.RawMessage(`null`)
		}
	case "array":
		value, err := json.Marshal(items)
		if err != nil {
			return nil, err
		}
		root["outbox"] = value
	default:
		return nil, errors.New("unknown outbox container shape")
	}
	raw, err := json.Marshal(root)
	if err != nil {
		return nil, err
	}
	if _, err = planOutboxSource(raw); err != nil {
		return nil, err
	}
	return raw, nil
}

func verifyOutboxLayout(root []byte) error {
	layout, err := splitOutboxLayout(root)
	if err != nil {
		return err
	}
	rebuilt, err := joinOutboxLayout(layout)
	if err != nil {
		return err
	}
	if !equalApplicationJSON(root, rebuilt) {
		return errors.New("outbox layout round-trip reconciliation failed")
	}
	return nil
}