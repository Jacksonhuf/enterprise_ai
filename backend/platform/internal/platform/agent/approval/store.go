package approval

import (
	"context"
	"sync"
)

type MemoryStore struct {
	mu      sync.RWMutex
	records map[string]Record
}

func NewMemoryStore() *MemoryStore {
	return &MemoryStore{records: make(map[string]Record)}
}

func (s *MemoryStore) Create(_ context.Context, record Record) (Record, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if _, exists := s.records[record.ID]; exists {
		return Record{}, ErrConflict
	}
	record.Version = 1
	s.records[record.ID] = record.Clone()
	return record.Clone(), nil
}

func (s *MemoryStore) Get(_ context.Context, id string) (Record, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	record, exists := s.records[id]
	if !exists {
		return Record{}, ErrNotFound
	}
	return record.Clone(), nil
}

func (s *MemoryStore) CompareAndSwap(
	_ context.Context, id string, expectedVersion uint64, next Record,
) (bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	current, exists := s.records[id]
	if !exists {
		return false, ErrNotFound
	}
	if current.Version != expectedVersion {
		return false, nil
	}
	next.ID = id
	next.Version = expectedVersion + 1
	s.records[id] = next.Clone()
	return true, nil
}
