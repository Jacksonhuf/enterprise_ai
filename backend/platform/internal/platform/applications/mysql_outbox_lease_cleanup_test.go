package applications

import (
	"context"
	"database/sql"
	"database/sql/driver"
	"errors"
	"io"
	"sync"
	"testing"
	"time"
)

// This SQL driver models session locks and pool reuse; it is not a MySQL PoC.
type leaseSQLFixture struct {
	mu                                sync.Mutex
	acquire, release                  driver.Value
	acquireErr, releaseErr            error
	opens, closes, held, releaseCalls int
	cleanupCanceled                   bool
	cleanupBudget                     time.Duration
	cleanupValue                      any
}
type leaseContextKey struct{}
type leaseConnector struct{ fixture *leaseSQLFixture }

func (c leaseConnector) Driver() driver.Driver { return leaseDriver{c.fixture} }
func (c leaseConnector) Connect(ctx context.Context) (driver.Conn, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	c.fixture.mu.Lock()
	c.fixture.opens++
	c.fixture.mu.Unlock()
	return &leaseSQLConn{f: c.fixture}, nil
}

type leaseDriver struct{ f *leaseSQLFixture }

func (d leaseDriver) Open(string) (driver.Conn, error) {
	return leaseConnector{d.f}.Connect(context.Background())
}

type leaseSQLConn struct {
	f      *leaseSQLFixture
	locked bool
}

func (c *leaseSQLConn) Prepare(string) (driver.Stmt, error) {
	return nil, errors.New("fixture: no prepared statements")
}
func (c *leaseSQLConn) Begin() (driver.Tx, error) { return nil, errors.New("fixture: no transactions") }
func (c *leaseSQLConn) Close() error {
	c.f.mu.Lock()
	defer c.f.mu.Unlock()
	c.f.closes++
	if c.locked {
		c.f.held--
		c.locked = false
	}
	return nil
}
func (c *leaseSQLConn) QueryContext(ctx context.Context, query string, args []driver.NamedValue) (driver.Rows, error) {
	c.f.mu.Lock()
	defer c.f.mu.Unlock()
	if len(args) != 1 || args[0].Value != outboxWorkerLockName {
		return nil, errors.New("fixture: wrong lock name")
	}
	switch query {
	case "SELECT GET_LOCK(?, 0)":
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		// An acquisition error may occur after the server took the lock.
		if c.f.acquire != int64(0) && !c.locked {
			c.locked = true
			c.f.held++
		}
		if c.f.acquireErr != nil {
			return nil, c.f.acquireErr
		}
		return &leaseSQLRows{value: c.f.acquire}, nil
	case "SELECT RELEASE_LOCK(?)":
		c.f.releaseCalls++
		c.f.cleanupCanceled = ctx.Err() != nil
		c.f.cleanupValue = ctx.Value(leaseContextKey{})
		if deadline, ok := ctx.Deadline(); ok {
			c.f.cleanupBudget = time.Until(deadline)
		}
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		if c.f.releaseErr != nil {
			return nil, c.f.releaseErr
		}
		if c.f.release == int64(1) && c.locked {
			c.locked = false
			c.f.held--
		}
		return &leaseSQLRows{value: c.f.release}, nil
	default:
		return nil, errors.New("fixture: unexpected query")
	}
}
func (c *leaseSQLConn) ExecContext(ctx context.Context, query string, args []driver.NamedValue) (driver.Result, error) {
	rows, err := c.QueryContext(ctx, query, args)
	if rows != nil {
		rows.Close()
	}
	return driver.RowsAffected(1), err
}

type leaseSQLRows struct {
	value driver.Value
	read  bool
}

func (*leaseSQLRows) Columns() []string { return []string{"lock_result"} }
func (*leaseSQLRows) Close() error      { return nil }
func (r *leaseSQLRows) Next(dst []driver.Value) error {
	if r.read {
		return io.EOF
	}
	r.read = true
	dst[0] = r.value
	return nil
}
func openLeaseSQLFixture(t *testing.T) (*Store, *leaseSQLFixture) {
	t.Helper()
	f := &leaseSQLFixture{acquire: int64(1), release: int64(1)}
	db := sql.OpenDB(leaseConnector{f})
	db.SetMaxOpenConns(1)
	t.Cleanup(func() { db.Close() })
	return &Store{db: db, dialect: "mysql"}, f
}

func TestOutboxLeaseCleanupAfterCancellation(t *testing.T) {
	s, f := openLeaseSQLFixture(t)
	ctx, cancel := context.WithCancel(context.WithValue(context.Background(), leaseContextKey{}, "trace-fixture"))
	defer cancel()
	ran, err := s.RunWithOutboxWorkerLease(ctx, func() error { cancel(); return context.Canceled })
	if !ran || !errors.Is(err, context.Canceled) {
		t.Fatalf("ran=%v err=%v", ran, err)
	}
	if f.releaseCalls != 1 || f.cleanupCanceled || f.cleanupBudget <= 0 || f.cleanupBudget > 5*time.Second || f.cleanupValue != "trace-fixture" {
		t.Fatalf("cleanup did not use independent bounded context: %+v", f)
	}
	if f.held != 0 || f.closes != 0 || s.db.Stats().Idle != 1 {
		t.Fatal("released session was not safely pooled")
	}
	if ran, err := s.RunWithOutboxWorkerLease(context.Background(), nil); !ran || err != nil {
		t.Fatal(ran, err)
	}
	if f.opens != 1 || f.held != 0 || f.releaseCalls != 2 {
		t.Fatal("clean session could not be reused")
	}
}

func TestOutboxLeaseCleanupDiscardsUnconfirmedRelease(t *testing.T) {
	fault := errors.New("fixture release fault")
	workErr := errors.New("fixture callback fault")
	for _, tc := range []struct {
		name  string
		value driver.Value
		err   error
	}{
		{"zero", int64(0), nil}, {"null", nil, nil}, {"unexpected", int64(2), nil}, {"query-error", nil, fault},
	} {
		t.Run(tc.name, func(t *testing.T) {
			s, f := openLeaseSQLFixture(t)
			f.release = tc.value
			f.releaseErr = tc.err
			ran, err := s.RunWithOutboxWorkerLease(context.Background(), func() error { return workErr })
			if !ran || !errors.Is(err, workErr) || (tc.err != nil && !errors.Is(err, tc.err)) {
				t.Fatal(ran, err)
			}
			if err.Error() == workErr.Error() {
				t.Fatal("release fault was hidden")
			}
			if f.closes != 1 || f.held != 0 || s.db.Stats().Idle != 0 {
				t.Fatal("possibly locked connection returned to pool")
			}
			f.release = int64(1)
			f.releaseErr = nil
			if ran, err := s.RunWithOutboxWorkerLease(context.Background(), nil); !ran || err != nil {
				t.Fatal(ran, err)
			}
			if f.opens != 2 || f.held != 0 {
				t.Fatal("next lease reused discarded session")
			}
		})
	}
}

func TestOutboxLeaseCleanupDistinguishesAcquisitionFaultAndContention(t *testing.T) {
	fault := errors.New("fixture acquisition fault")
	for _, tc := range []struct {
		name  string
		value driver.Value
		err   error
		busy  bool
	}{
		{"busy", int64(0), nil, true}, {"null", nil, nil, false}, {"unexpected", int64(2), nil, false}, {"query-error", int64(1), fault, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			s, f := openLeaseSQLFixture(t)
			f.acquire = tc.value
			f.acquireErr = tc.err
			called := false
			ran, err := s.RunWithOutboxWorkerLease(context.Background(), func() error { called = true; return nil })
			if ran || called || (err == nil) != tc.busy {
				t.Fatalf("ran=%v called=%v err=%v", ran, called, err)
			}
			if tc.err != nil && !errors.Is(err, tc.err) {
				t.Fatal("acquisition cause lost")
			}
			if f.releaseCalls != 0 || f.held != 0 {
				t.Fatal("unknown lease was executed or retained")
			}
			if tc.busy {
				if f.closes != 0 || s.db.Stats().Idle != 1 {
					t.Fatal("busy session should be reusable")
				}
			} else if f.closes != 1 || s.db.Stats().Idle != 0 {
				t.Fatal("ambiguous acquisition session was pooled")
			}
		})
	}
}

func TestOutboxLeaseCleanupOnCallbackPanic(t *testing.T) {
	for _, releaseFails := range []bool{false, true} {
		s, f := openLeaseSQLFixture(t)
		if releaseFails {
			f.releaseErr = errors.New("fixture release fault")
		}
		ctx, cancel := context.WithCancel(context.Background())
		func() {
			defer func() {
				if recover() != "fixture panic" {
					t.Error("callback panic was not preserved")
				}
			}()
			s.RunWithOutboxWorkerLease(ctx, func() error { cancel(); panic("fixture panic") })
		}()
		cancel()
		if f.releaseCalls != 1 || f.cleanupCanceled || f.held != 0 {
			t.Fatal("panic left lease held")
		}
		if releaseFails && (f.closes != 1 || s.db.Stats().Idle != 0) {
			t.Fatal("failed panic cleanup session was pooled")
		}
	}
}

func TestOutboxLeaseCleanupFailureAfterSuccessfulCallback(t *testing.T) {
	s, f := openLeaseSQLFixture(t)
	fault := errors.New("fixture release fault")
	f.releaseErr = fault
	ran, err := s.RunWithOutboxWorkerLease(context.Background(), func() error { return nil })
	if !ran || !errors.Is(err, fault) {
		t.Fatal("successful callback hid release failure", ran, err)
	}
	if f.closes != 1 || f.held != 0 || s.db.Stats().Idle != 0 {
		t.Fatal("failed cleanup session was pooled")
	}
}

func TestOutboxLeaseCleanupAlreadyCanceledDoesNotConnect(t *testing.T) {
	s, f := openLeaseSQLFixture(t)
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	ran, err := s.RunWithOutboxWorkerLease(ctx, func() error { t.Error("canceled callback ran"); return nil })
	if ran || !errors.Is(err, context.Canceled) || f.opens != 0 {
		t.Fatal(ran, err, f.opens)
	}
}
