package applications

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

// ReadSessionAccessContext loads one tenant-scoped session, its bound
// application, and the grants needed to decide message visibility. It avoids
// reconstructing unrelated sessions and messages on relational backends.
func (s *Store) ReadSessionAccessContext(parent context.Context, tenantID, sessionID string) (Session, State, error) {
	if s.db == nil || s.dialect != "mysql" {
		return s.readSessionAccessFallback(tenantID, sessionID)
	}
	ctx, cancel := context.WithTimeout(parent, 5*time.Second)
	defer cancel()
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true, Isolation: sql.LevelRepeatableRead})
	if err != nil {
		return Session{}, State{}, err
	}
	defer tx.Rollback()
	var version int
	if err = tx.QueryRowContext(ctx, `SELECT schema_version FROM cognara_fg_state WHERE id=1`).Scan(&version); err != nil {
		return Session{}, State{}, err
	}
	if version < 5 {
		if err = tx.Rollback(); err != nil {
			return Session{}, State{}, err
		}
		return s.readSessionAccessFallback(tenantID, sessionID)
	}
	if version > 9 {
		return Session{}, State{}, errors.New("unsupported state schema")
	}

	var appID, ownerID string
	var header []byte
	err = tx.QueryRowContext(ctx, `SELECT app_id,owner_id,raw_payload FROM cognara_fg_sessions WHERE tenant_id=? AND session_id=?`,
		[]byte(tenantID), []byte(sessionID)).Scan(&appID, &ownerID, &header)
	if errors.Is(err, sql.ErrNoRows) {
		return Session{}, State{}, ErrSessionUnavailable
	}
	if err != nil {
		return Session{}, State{}, err
	}
	var session Session
	if json.Unmarshal(header, &session) != nil || session.ID != sessionID || session.TenantID != tenantID ||
		session.AppID != appID || session.OwnerID != ownerID {
		return Session{}, State{}, errors.New("session access payload invalid")
	}
	messages, err := loadAccessSessionMessages(ctx, tx, tenantID, sessionID)
	if err != nil {
		return Session{}, State{}, err
	}
	session.Messages = messages
	a, err := loadAccessApplication(ctx, tx, tenantID, appID)
	if err != nil {
		return Session{}, State{}, err
	}
	grants, err := loadAccessGrants(ctx, tx, tenantID, appID)
	if err != nil {
		return Session{}, State{}, err
	}
	st := State{
		Apps:     map[string]App{a.ID: a},
		Grants:   grants,
		Sessions: map[string]Session{session.ID: session},
	}
	if err = tx.Commit(); err != nil {
		return Session{}, State{}, err
	}
	return session, st, nil
}

func (s *Store) readSessionAccessFallback(tenantID, sessionID string) (Session, State, error) {
	st := s.ReadOperational()
	session, ok := st.Sessions[sessionID]
	if !ok || session.TenantID != tenantID {
		return Session{}, st, ErrSessionUnavailable
	}
	return session, st, nil
}

func loadAccessSessionMessages(ctx context.Context, tx *sql.Tx, tenantID, sessionID string) ([]Message, error) {
	rows, err := tx.QueryContext(ctx, `SELECT message_id,ordinal,raw_payload FROM cognara_fg_session_messages WHERE tenant_id=? AND session_id=? ORDER BY ordinal`,
		[]byte(tenantID), []byte(sessionID))
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	messages := []Message{}
	var expected uint
	for rows.Next() {
		var messageID string
		var ordinal uint
		var raw []byte
		if err = rows.Scan(&messageID, &ordinal, &raw); err != nil {
			return nil, err
		}
		expected++
		var message Message
		if ordinal != expected || json.Unmarshal(raw, &message) != nil ||
			message.ID != messageID || message.SessionID != sessionID {
			return nil, errors.New("session access message payload invalid")
		}
		messages = append(messages, message)
	}
	return messages, rows.Err()
}

func loadAccessApplication(ctx context.Context, tx *sql.Tx, tenantID, appID string) (App, error) {
	var header, draft []byte
	err := tx.QueryRowContext(ctx, `SELECT a.raw_payload,d.raw_payload FROM cognara_fg_applications a JOIN cognara_fg_application_drafts d ON d.tenant_id=a.tenant_id AND d.app_id=a.app_id WHERE a.tenant_id=? AND a.app_id=?`,
		[]byte(tenantID), []byte(appID)).Scan(&header, &draft)
	if err != nil {
		return App{}, err
	}
	var a App
	if json.Unmarshal(header, &a) != nil || a.ID != appID || a.TenantID != tenantID || json.Unmarshal(draft, &a.Draft) != nil {
		return App{}, errors.New("application access payload invalid")
	}
	rows, err := tx.QueryContext(ctx, `SELECT raw_payload FROM cognara_fg_application_releases WHERE tenant_id=? AND app_id=? ORDER BY ordinal`,
		[]byte(tenantID), []byte(appID))
	if err != nil {
		return App{}, err
	}
	defer rows.Close()
	a.Releases = []Release{}
	for rows.Next() {
		var raw []byte
		if err = rows.Scan(&raw); err != nil {
			return App{}, err
		}
		var release Release
		if json.Unmarshal(raw, &release) != nil || release.ID == "" || release.AppID != appID {
			return App{}, errors.New("application access release payload invalid")
		}
		a.Releases = append(a.Releases, release)
	}
	return a, rows.Err()
}

func loadAccessGrants(ctx context.Context, tx *sql.Tx, tenantID, appID string) ([]Grant, error) {
	rows, err := tx.QueryContext(ctx, `SELECT raw_payload FROM cognara_fg_grants WHERE tenant_id=? AND ((resource_id=? AND action=?) OR (subject_type=? AND subject_id=?))`,
		[]byte(tenantID), []byte(appID), "application.use", "APPLICATION", []byte(appID))
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	grants := []Grant{}
	for rows.Next() {
		var raw []byte
		if err = rows.Scan(&raw); err != nil {
			return nil, err
		}
		var grant Grant
		if json.Unmarshal(raw, &grant) != nil || grant.ID == "" || grant.TenantID != tenantID {
			return nil, errors.New("grant access payload invalid")
		}
		grants = append(grants, grant)
	}
	return grants, rows.Err()
}
