package applications

import (
	"context"
	"errors"
	"fmt"
	"time"
)

// ForceValidationOnlyPublishedApp switches the seeded acceptance app onto the
// deterministic validation-only chat branch. JSON/SQLite stores accept an
// in-memory State rewrite; MySQL schema3+ requires the relational draft /
// release-check / publish writers because generic Update rejects app mutations.
func ForceValidationOnlyPublishedApp(ctx context.Context, s *Store) error {
	if s == nil {
		return errors.New("store is required")
	}
	err := s.Update(func(st *State) error {
		if _, ok := st.Apps["channel-replenishment"]; !ok {
			return errors.New("channel-replenishment fixture is missing")
		}
		UseValidationOnlyFixture(st)
		return nil
	})
	if err == nil {
		return nil
	}
	if !errors.Is(err, ErrRelationalApplicationDomain) {
		return err
	}
	return forceValidationOnlyViaRelationalWriters(ctx, s)
}

func forceValidationOnlyViaRelationalWriters(ctx context.Context, s *Store) error {
	application, ok := s.Read().Apps["channel-replenishment"]
	if !ok {
		return errors.New("channel-replenishment fixture is missing")
	}
	cfg := application.Draft
	cfg.ModelPrompt.ModelID = ValidationOnlyModelID
	actor := "demo-engineer"
	saved, handled, err := s.TrySaveApplicationDraftV3(ctx, application.TenantID, application.ID, actor, "", "", application.Revision, cfg)
	if err != nil {
		return err
	}
	if !handled {
		return errors.New("relational draft save was not handled")
	}
	check, handled, err := s.TryRecordReleaseCheckV3(
		ctx, application.TenantID, saved.ID, actor, saved.Revision,
		"validation-only-fixture", time.Now().Add(5*time.Minute),
	)
	if err != nil {
		return err
	}
	if !handled {
		return errors.New("relational release check was not handled")
	}
	current := s.Read().Apps[saved.ID]
	_, handled, err = s.TryPublishReleaseV3(
		ctx, application.TenantID, saved.ID, actor, "", "",
		check.ID, saved.Revision, current.CurrentReleaseID, "validation-only fixture",
	)
	if err != nil {
		return err
	}
	if !handled {
		return errors.New("relational publish was not handled")
	}
	release, ok := Current(s.Read().Apps["channel-replenishment"])
	if !ok || release.Config.ModelPrompt.ModelID != ValidationOnlyModelID {
		return fmt.Errorf("published model_id=%q want %q", release.Config.ModelPrompt.ModelID, ValidationOnlyModelID)
	}
	return nil
}
