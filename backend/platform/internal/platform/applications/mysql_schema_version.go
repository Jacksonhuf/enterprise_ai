package applications

import "context"

// MySQLOutboxTurnCoCommitEnabled is true when chat turns may append audit and outbox in one session commit (schema 9).
func (s *Store) MySQLOutboxTurnCoCommitEnabled(ctx context.Context) (bool, error) {
	if s.dialect != "mysql" || s.db == nil {
		return false, nil
	}
	var version int
	if err := s.db.QueryRowContext(ctx, `SELECT schema_version FROM cognara_fg_state WHERE id=1`).Scan(&version); err != nil {
		return false, err
	}
	return version == 9, nil
}