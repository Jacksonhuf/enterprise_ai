package applications

import (
	"bufio"
	"bytes"
	"context"
	"fmt"
	"io"
	"os"
	"os/exec"
	"strings"
	"testing"
	"time"

	"github.com/Tencent/WeKnora/internal/platform/testsupport"
)

// TestOutboxWorkerLeaseExclusiveAcrossProcesses re-executes the test binary as
// a separate writer. The child owns the MySQL advisory lock while the parent
// uses a different connection pool and must observe ordinary contention.
func TestOutboxWorkerLeaseExclusiveAcrossProcesses(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema9IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	store, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()

	cmd, stdin, stderr := startOutboxWorkerLeaseChild(t, dsn)
	defer stopOutboxWorkerLeaseChild(cmd)

	available, err := store.PingOutboxWorkerLease(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if available {
		t.Fatal("parent acquired lease while child process held it")
	}

	if err = stdin.Close(); err != nil {
		t.Fatal(err)
	}
	if err = cmd.Wait(); err != nil {
		t.Fatalf("child lease owner failed: %v stderr=%s", err, stderr.String())
	}
	available, err = store.PingOutboxWorkerLease(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if !available {
		t.Fatal("parent lease remained blocked after child exited")
	}
}

func TestOutboxWorkerLeaseReleasedAfterProcessKill(t *testing.T) {
	if os.Getenv("COGNARA_REQUIRE_MYSQL_TESTS") != "1" {
		t.Skip("MySQL gated")
	}
	ctx := context.Background()
	dsn := testsupport.MySQLDSN(t)
	if err := PrepareSchema9IntegrationDB(ctx, dsn); err != nil {
		t.Fatal(err)
	}
	store, err := OpenMySQL(dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer store.Close()

	cmd, _, stderr := startOutboxWorkerLeaseChild(t, dsn)
	defer stopOutboxWorkerLeaseChild(cmd)
	available, err := store.PingOutboxWorkerLease(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if available {
		t.Fatal("parent acquired lease while child process held it")
	}
	if err = cmd.Process.Kill(); err != nil {
		t.Fatal(err)
	}
	if err = cmd.Wait(); err == nil {
		t.Fatal("expected killed child to exit unsuccessfully")
	}

	deadline := time.Now().Add(5 * time.Second)
	for {
		available, err = store.PingOutboxWorkerLease(ctx)
		if err != nil {
			t.Fatal(err)
		}
		if available {
			break
		}
		if time.Now().After(deadline) {
			t.Fatalf("lease was not released after child kill stderr=%s", stderr.String())
		}
		time.Sleep(50 * time.Millisecond)
	}
}

// TestOutboxWorkerLeaseChildProcess is an executable helper selected only by
// startOutboxWorkerLeaseChild. A normal test run skips it.
func TestOutboxWorkerLeaseChildProcess(t *testing.T) {
	if os.Getenv("COGNARA_OUTBOX_LEASE_CHILD") != "1" {
		t.Skip("subprocess helper")
	}
	runOutboxWorkerLeaseChild()
}

func startOutboxWorkerLeaseChild(t *testing.T, dsn string) (*exec.Cmd, io.WriteCloser, *bytes.Buffer) {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=^TestOutboxWorkerLeaseChildProcess$")
	cmd.Env = append(os.Environ(),
		"COGNARA_OUTBOX_LEASE_CHILD=1",
		"COGNARA_CROSS_PROCESS_MYSQL_DSN="+dsn,
	)
	stdin, err := cmd.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	if err = cmd.Start(); err != nil {
		t.Fatal(err)
	}

	locked := make(chan string, 1)
	go func() {
		scanner := bufio.NewScanner(stdout)
		if scanner.Scan() {
			locked <- scanner.Text()
			return
		}
		locked <- "child exited before acquiring lease"
	}()
	select {
	case line := <-locked:
		if strings.TrimSpace(line) != "LOCKED" {
			stopOutboxWorkerLeaseChild(cmd)
			t.Fatalf("child lock handshake: %q stderr=%s", line, stderr.String())
		}
	case <-time.After(10 * time.Second):
		stopOutboxWorkerLeaseChild(cmd)
		t.Fatal("child outbox worker did not acquire lease")
	}
	return cmd, stdin, &stderr
}

func stopOutboxWorkerLeaseChild(cmd *exec.Cmd) {
	if cmd == nil || cmd.ProcessState != nil {
		return
	}
	_ = cmd.Process.Kill()
	_ = cmd.Wait()
}

func runOutboxWorkerLeaseChild() {
	dsn := os.Getenv("COGNARA_CROSS_PROCESS_MYSQL_DSN")
	store, err := OpenMySQL(dsn)
	if err != nil {
		fmt.Fprintln(os.Stderr, "child open mysql failed")
		os.Exit(2)
	}
	defer store.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	ran, err := store.RunWithOutboxWorkerLease(ctx, func() error {
		fmt.Fprintln(os.Stdout, "LOCKED")
		_, err := io.Copy(io.Discard, os.Stdin)
		return err
	})
	if err != nil || !ran {
		fmt.Fprintln(os.Stderr, "child lease acquisition or release failed")
		os.Exit(3)
	}
}
