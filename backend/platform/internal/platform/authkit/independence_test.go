package authkit

import (
	"go/parser"
	"go/token"
	"path/filepath"
	"strings"
	"testing"
)

func TestAuthKitHasNoHostApplicationImports(t *testing.T) {
	files, err := filepath.Glob("*.go")
	if err != nil {
		t.Fatal(err)
	}
	forbidden := []string{
		"github.com/Tencent/WeKnora/internal/application",
		"github.com/Tencent/WeKnora/internal/platform/api",
		"github.com/Tencent/WeKnora/internal/platform/applications",
		"github.com/Tencent/WeKnora/internal/platform/governance",
		"github.com/Tencent/WeKnora/internal/types",
		"gorm.io/",
	}
	for _, file := range files {
		if strings.HasSuffix(file, "_test.go") {
			continue
		}
		parsed, err := parser.ParseFile(token.NewFileSet(), file, nil, parser.ImportsOnly)
		if err != nil {
			t.Fatal(err)
		}
		for _, spec := range parsed.Imports {
			path := strings.Trim(spec.Path.Value, `"`)
			for _, prefix := range forbidden {
				if strings.HasPrefix(path, prefix) {
					t.Fatalf("%s imports host-coupled package %s", file, path)
				}
			}
		}
	}
}
