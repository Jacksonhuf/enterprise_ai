package authkit

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

type persistedState struct {
	Version       int                         `json:"version"`
	Users         map[string]User             `json:"users"`
	Identities    map[string]string           `json:"identities"`
	RefreshTokens map[string]RefreshRecord    `json:"refresh_tokens"`
	RevokedAccess map[string]time.Time        `json:"revoked_access"`
	LogoutTokens  map[string]time.Time        `json:"logout_tokens"`
	LoginStates   map[string]LoginStateRecord `json:"login_states"`
}

// FileStore is an independent, single-host persistence implementation. It
// stores identities and refresh state, never raw access/refresh tokens.
type FileStore struct {
	mu    sync.Mutex
	path  string
	state persistedState
}

func NewFileStore(path string) (*FileStore, error) {
	store := &FileStore{
		path: strings.TrimSpace(path),
		state: persistedState{
			Version:       1,
			Users:         map[string]User{},
			Identities:    map[string]string{},
			RefreshTokens: map[string]RefreshRecord{},
			RevokedAccess: map[string]time.Time{},
			LogoutTokens:  map[string]time.Time{},
			LoginStates:   map[string]LoginStateRecord{},
		},
	}
	if store.path == "" {
		return store, nil
	}
	raw, err := os.ReadFile(store.path)
	if errors.Is(err, os.ErrNotExist) {
		return store, nil
	}
	if err != nil {
		return nil, fmt.Errorf("read authkit store: %w", err)
	}
	if err := json.Unmarshal(raw, &store.state); err != nil {
		return nil, fmt.Errorf("decode authkit store: %w", err)
	}
	store.initialize()
	return store, nil
}

func (s *FileStore) initialize() {
	if s.state.Version == 0 {
		s.state.Version = 1
	}
	if s.state.Users == nil {
		s.state.Users = map[string]User{}
	}
	if s.state.Identities == nil {
		s.state.Identities = map[string]string{}
	}
	if s.state.RefreshTokens == nil {
		s.state.RefreshTokens = map[string]RefreshRecord{}
	}
	if s.state.RevokedAccess == nil {
		s.state.RevokedAccess = map[string]time.Time{}
	}
	if s.state.LogoutTokens == nil {
		s.state.LogoutTokens = map[string]time.Time{}
	}
	if s.state.LoginStates == nil {
		s.state.LoginStates = map[string]LoginStateRecord{}
	}
}

func (s *FileStore) FindOrProvision(ctx context.Context, identity Identity) (User, error) {
	if err := ctx.Err(); err != nil {
		return User{}, err
	}
	if strings.TrimSpace(identity.Issuer) == "" || strings.TrimSpace(identity.Subject) == "" ||
		strings.TrimSpace(identity.TenantID) == "" || !validRole(identity.Role) {
		return User{}, errors.New("authkit identity is incomplete")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	key := identityKey(identity.Issuer, identity.Subject)
	if userID := s.state.Identities[key]; userID != "" {
		user, ok := s.state.Users[userID]
		if !ok || !user.Active {
			return User{}, ErrIdentityDisabled
		}
		previous := user
		user.Name = firstNonEmpty(identity.Name, user.Name)
		user.Email = firstNonEmpty(identity.Email, user.Email)
		user.TenantID = identity.TenantID
		user.Role = identity.Role
		user.Scope = firstNonEmpty(identity.Scope, user.Scope)
		user.Groups = append([]string(nil), identity.Groups...)
		user.UpdatedAt = time.Now().UTC()
		s.state.Users[user.ID] = user
		if err := s.saveLocked(); err != nil {
			s.state.Users[user.ID] = previous
			return User{}, err
		}
		return user, nil
	}
	if identity.Email != "" {
		for _, existing := range s.state.Users {
			if strings.EqualFold(existing.Email, identity.Email) {
				return User{}, ErrIdentityConflict
			}
		}
	}
	now := time.Now().UTC()
	userID, err := randomID("usr")
	if err != nil {
		return User{}, err
	}
	user := User{
		ID: userID, Issuer: identity.Issuer, Subject: identity.Subject,
		Email: identity.Email, Name: firstNonEmpty(identity.Name, identity.Email, identity.Subject),
		TenantID: identity.TenantID, Role: identity.Role,
		Scope:  firstNonEmpty(identity.Scope, "default"),
		Groups: append([]string(nil), identity.Groups...), Active: true,
		CreatedAt: now, UpdatedAt: now,
	}
	s.state.Users[user.ID] = user
	s.state.Identities[key] = user.ID
	if err := s.saveLocked(); err != nil {
		delete(s.state.Users, user.ID)
		delete(s.state.Identities, key)
		return User{}, err
	}
	return user, nil
}

func (s *FileStore) Find(ctx context.Context, identity Identity) (User, error) {
	if err := ctx.Err(); err != nil {
		return User{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	userID := s.state.Identities[identityKey(identity.Issuer, identity.Subject)]
	user, ok := s.state.Users[userID]
	if !ok {
		return User{}, ErrIdentityNotFound
	}
	if !user.Active {
		return User{}, ErrIdentityDisabled
	}
	return user, nil
}

func (s *FileStore) User(ctx context.Context, id string) (User, error) {
	if err := ctx.Err(); err != nil {
		return User{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	user, ok := s.state.Users[id]
	if !ok || !user.Active {
		return User{}, ErrIdentityDisabled
	}
	return user, nil
}

func (s *FileStore) DirectoryUser(ctx context.Context, id string) (User, error) {
	if err := ctx.Err(); err != nil {
		return User{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	user, ok := s.state.Users[id]
	if !ok {
		return User{}, ErrIdentityNotFound
	}
	user.Groups = append([]string(nil), user.Groups...)
	return user, nil
}

func (s *FileStore) ListUsers(ctx context.Context) ([]User, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	users := make([]User, 0, len(s.state.Users))
	for _, user := range s.state.Users {
		user.Groups = append([]string(nil), user.Groups...)
		users = append(users, user)
	}
	sort.Slice(users, func(i, j int) bool { return users[i].ID < users[j].ID })
	return users, nil
}

func (s *FileStore) SetUserActive(ctx context.Context, id string, active bool) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	user, ok := s.state.Users[id]
	if !ok {
		return ErrIdentityNotFound
	}
	previous := user
	user.Active = active
	user.UpdatedAt = time.Now().UTC()
	s.state.Users[id] = user
	if err := s.saveLocked(); err != nil {
		s.state.Users[id] = previous
		return err
	}
	return nil
}

func (s *FileStore) SetUserRole(ctx context.Context, id, role string) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if !validRole(role) {
		return errors.New("invalid user role")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	user, ok := s.state.Users[id]
	if !ok {
		return ErrIdentityNotFound
	}
	previous := user
	user.Role = role
	user.UpdatedAt = time.Now().UTC()
	s.state.Users[id] = user
	if err := s.saveLocked(); err != nil {
		s.state.Users[id] = previous
		return err
	}
	return nil
}

func (s *FileStore) CreateRefresh(ctx context.Context, record RefreshRecord) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if record.Hash == "" || record.UserID == "" || record.FamilyID == "" || record.ExpiresAt.IsZero() {
		return errors.New("refresh record is incomplete")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.cleanupExpiredLocked(time.Now().UTC())
	if _, exists := s.state.RefreshTokens[record.Hash]; exists {
		return errors.New("refresh token already exists")
	}
	record.CreatedAt = time.Now().UTC()
	previous := s.state.RefreshTokens[record.Hash]
	s.state.RefreshTokens[record.Hash] = record
	if err := s.saveLocked(); err != nil {
		if previous.Hash == "" {
			delete(s.state.RefreshTokens, record.Hash)
		} else {
			s.state.RefreshTokens[record.Hash] = previous
		}
		return err
	}
	return nil
}

func (s *FileStore) RotateRefresh(ctx context.Context, oldHash, nextHash string, expiresAt time.Time) (RefreshRecord, error) {
	if err := ctx.Err(); err != nil {
		return RefreshRecord{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now().UTC()
	s.cleanupExpiredLocked(now)
	record, ok := s.state.RefreshTokens[oldHash]
	if !ok || !record.RevokedAt.IsZero() || !record.ExpiresAt.After(now) {
		return RefreshRecord{}, ErrInvalidRefresh
	}
	user, ok := s.state.Users[record.UserID]
	if !ok || !user.Active {
		return RefreshRecord{}, ErrIdentityDisabled
	}
	if nextHash == "" || !expiresAt.After(now) {
		return RefreshRecord{}, errors.New("rotated refresh token is incomplete")
	}
	if _, exists := s.state.RefreshTokens[nextHash]; exists {
		return RefreshRecord{}, errors.New("rotated refresh token already exists")
	}
	previousRecord := record
	record.RevokedAt = now
	next := RefreshRecord{
		Hash: nextHash, UserID: record.UserID, FamilyID: record.FamilyID,
		ExpiresAt: expiresAt.UTC(), CreatedAt: now,
	}
	s.state.RefreshTokens[oldHash] = record
	s.state.RefreshTokens[next.Hash] = next
	if err := s.saveLocked(); err != nil {
		s.state.RefreshTokens[oldHash] = previousRecord
		delete(s.state.RefreshTokens, next.Hash)
		return RefreshRecord{}, err
	}
	return next, nil
}

func (s *FileStore) RevokeUserRefresh(ctx context.Context, userID string, at time.Time) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if userID == "" {
		return nil
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.cleanupExpiredLocked(at.UTC())
	previous := map[string]RefreshRecord{}
	for hash, record := range s.state.RefreshTokens {
		if record.UserID == userID && record.RevokedAt.IsZero() {
			previous[hash] = record
			record.RevokedAt = at.UTC()
			s.state.RefreshTokens[hash] = record
		}
	}
	if err := s.saveLocked(); err != nil {
		for hash, record := range previous {
			s.state.RefreshTokens[hash] = record
		}
		return err
	}
	return nil
}

func (s *FileStore) RevokeUserSessionsForLogout(
	ctx context.Context, userID, logoutTokenHash string, replayUntil, at time.Time,
) (bool, error) {
	if err := ctx.Err(); err != nil {
		return false, err
	}
	if strings.TrimSpace(userID) == "" || strings.TrimSpace(logoutTokenHash) == "" ||
		!replayUntil.After(at) {
		return false, errors.New("logout revocation record is incomplete")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.cleanupExpiredLocked(at.UTC())
	if previous, exists := s.state.LogoutTokens[logoutTokenHash]; exists && previous.After(at) {
		return false, nil
	}
	user, ok := s.state.Users[userID]
	if !ok {
		return false, ErrIdentityNotFound
	}
	previousUser := user
	previousRefresh := map[string]RefreshRecord{}
	previousLogout, hadPreviousLogout := s.state.LogoutTokens[logoutTokenHash]
	user.SessionVersion++
	user.UpdatedAt = at.UTC()
	s.state.Users[userID] = user
	for hash, record := range s.state.RefreshTokens {
		if record.UserID == userID && record.RevokedAt.IsZero() {
			previousRefresh[hash] = record
			record.RevokedAt = at.UTC()
			s.state.RefreshTokens[hash] = record
		}
	}
	s.state.LogoutTokens[logoutTokenHash] = replayUntil.UTC()
	if err := s.saveLocked(); err != nil {
		s.state.Users[userID] = previousUser
		for hash, record := range previousRefresh {
			s.state.RefreshTokens[hash] = record
		}
		if hadPreviousLogout {
			s.state.LogoutTokens[logoutTokenHash] = previousLogout
		} else {
			delete(s.state.LogoutTokens, logoutTokenHash)
		}
		return false, err
	}
	return true, nil
}

func (s *FileStore) RevokeRefreshToken(ctx context.Context, hash string, at time.Time) (RefreshRecord, error) {
	if err := ctx.Err(); err != nil {
		return RefreshRecord{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	record, ok := s.state.RefreshTokens[hash]
	if !ok {
		return RefreshRecord{}, ErrInvalidRefresh
	}
	if record.RevokedAt.IsZero() {
		previous := record
		record.RevokedAt = at.UTC()
		s.state.RefreshTokens[hash] = record
		if err := s.saveLocked(); err != nil {
			s.state.RefreshTokens[hash] = previous
			return RefreshRecord{}, err
		}
	}
	return record, nil
}

func (s *FileStore) RevokeAccess(ctx context.Context, tokenID string, expiresAt time.Time) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if tokenID == "" {
		return nil
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	previous, existed := s.state.RevokedAccess[tokenID]
	s.state.RevokedAccess[tokenID] = expiresAt.UTC()
	if err := s.saveLocked(); err != nil {
		if existed {
			s.state.RevokedAccess[tokenID] = previous
		} else {
			delete(s.state.RevokedAccess, tokenID)
		}
		return err
	}
	return nil
}

func (s *FileStore) AccessRevoked(ctx context.Context, tokenID string, now time.Time) (bool, error) {
	if err := ctx.Err(); err != nil {
		return false, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	changed := false
	for id, expiresAt := range s.state.RevokedAccess {
		if !expiresAt.After(now) {
			delete(s.state.RevokedAccess, id)
			changed = true
		}
	}
	if changed {
		if err := s.saveLocked(); err != nil {
			return false, err
		}
	}
	expiresAt, exists := s.state.RevokedAccess[tokenID]
	return exists && expiresAt.After(now), nil
}

func (s *FileStore) SaveLoginState(ctx context.Context, record LoginStateRecord) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if record.Hash == "" || record.Nonce == "" || record.Verifier == "" || record.ExpiresAt.IsZero() {
		return errors.New("login state record is incomplete")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now().UTC()
	s.cleanupExpiredLocked(now)
	record.CreatedAt = now
	s.state.LoginStates[record.Hash] = record
	if err := s.saveLocked(); err != nil {
		delete(s.state.LoginStates, record.Hash)
		return err
	}
	return nil
}

func (s *FileStore) ConsumeLoginState(ctx context.Context, hash string, now time.Time) (LoginStateRecord, error) {
	if err := ctx.Err(); err != nil {
		return LoginStateRecord{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	record, ok := s.state.LoginStates[hash]
	if !ok || !record.ExpiresAt.After(now) {
		delete(s.state.LoginStates, hash)
		return LoginStateRecord{}, ErrInvalidState
	}
	delete(s.state.LoginStates, hash)
	if err := s.saveLocked(); err != nil {
		s.state.LoginStates[hash] = record
		return LoginStateRecord{}, err
	}
	return record, nil
}

func (s *FileStore) saveLocked() error {
	if s.path == "" {
		return nil
	}
	if err := os.MkdirAll(filepath.Dir(s.path), 0o700); err != nil {
		return fmt.Errorf("create authkit store directory: %w", err)
	}
	raw, err := json.MarshalIndent(s.state, "", "  ")
	if err != nil {
		return err
	}
	file, err := os.CreateTemp(filepath.Dir(s.path), ".authkit-*")
	if err != nil {
		return err
	}
	temp := file.Name()
	defer os.Remove(temp)
	if err = file.Chmod(0o600); err == nil {
		_, err = file.Write(raw)
	}
	if err == nil {
		err = file.Sync()
	}
	closeErr := file.Close()
	if err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	return os.Rename(temp, s.path)
}

func (s *FileStore) cleanupExpiredLocked(now time.Time) {
	for hash, record := range s.state.RefreshTokens {
		if !record.ExpiresAt.After(now) {
			delete(s.state.RefreshTokens, hash)
		}
	}
	for hash, record := range s.state.LoginStates {
		if !record.ExpiresAt.After(now) {
			delete(s.state.LoginStates, hash)
		}
	}
	for tokenID, expiresAt := range s.state.RevokedAccess {
		if !expiresAt.After(now) {
			delete(s.state.RevokedAccess, tokenID)
		}
	}
	for hash, expiresAt := range s.state.LogoutTokens {
		if !expiresAt.After(now) {
			delete(s.state.LogoutTokens, hash)
		}
	}
}

func identityKey(issuer, subject string) string {
	return strings.TrimSpace(issuer) + "\x00" + strings.TrimSpace(subject)
}

func randomID(prefix string) (string, error) {
	value, err := randomToken(12)
	if err != nil {
		return "", err
	}
	return prefix + "_" + value, nil
}

func hashToken(raw string) string {
	sum := sha256.Sum256([]byte(raw))
	return hex.EncodeToString(sum[:])
}

func validRole(role string) bool {
	return role == "user" || role == "engineer" || role == "admin"
}

func firstNonEmpty(values ...string) string {
	for _, value := range values {
		if strings.TrimSpace(value) != "" {
			return strings.TrimSpace(value)
		}
	}
	return ""
}

func randomBytes(size int) ([]byte, error) {
	value := make([]byte, size)
	if _, err := rand.Read(value); err != nil {
		return nil, err
	}
	return value, nil
}
