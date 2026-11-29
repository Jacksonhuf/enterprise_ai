package applications

import "testing"

func TestMySQLPoolSettingsDefaultsAndOverrides(t *testing.T) {
	t.Setenv("COGNARA_MYSQL_MAX_OPEN_CONNS", "")
	t.Setenv("COGNARA_MYSQL_MAX_IDLE_CONNS", "")
	maxOpen, maxIdle, err := mysqlPoolSettings()
	if err != nil || maxOpen != 4 || maxIdle != 2 {
		t.Fatalf("defaults = (%d,%d,%v), want (4,2,nil)", maxOpen, maxIdle, err)
	}

	t.Setenv("COGNARA_MYSQL_MAX_OPEN_CONNS", "16")
	t.Setenv("COGNARA_MYSQL_MAX_IDLE_CONNS", "8")
	maxOpen, maxIdle, err = mysqlPoolSettings()
	if err != nil || maxOpen != 16 || maxIdle != 8 {
		t.Fatalf("override = (%d,%d,%v), want (16,8,nil)", maxOpen, maxIdle, err)
	}
}

func TestMySQLPoolSettingsRejectsInvalidValues(t *testing.T) {
	tests := []struct {
		name    string
		maxOpen string
		maxIdle string
	}{
		{name: "non integer open", maxOpen: "many", maxIdle: "2"},
		{name: "zero open", maxOpen: "0", maxIdle: "0"},
		{name: "open too large", maxOpen: "257", maxIdle: "1"},
		{name: "negative idle", maxOpen: "4", maxIdle: "-1"},
		{name: "idle too large", maxOpen: "4", maxIdle: "257"},
		{name: "idle exceeds open", maxOpen: "4", maxIdle: "5"},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			t.Setenv("COGNARA_MYSQL_MAX_OPEN_CONNS", test.maxOpen)
			t.Setenv("COGNARA_MYSQL_MAX_IDLE_CONNS", test.maxIdle)
			if _, _, err := mysqlPoolSettings(); err == nil {
				t.Fatal("expected invalid MySQL pool configuration")
			}
		})
	}
}
