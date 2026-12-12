package runtime

import (
	"go/parser"
	"go/token"
	"path/filepath"
	"strings"
	"testing"
)

func TestRuntimeHasNoWeKnoraHostRuntimeImports(t *testing.T) {
	files, err := filepath.Glob("*.go")
	if err != nil {
		t.Fatal(err)
	}
	for _, file := range files {
		if strings.HasSuffix(file, "_test.go") {
			continue
		}
		parsed, err := parser.ParseFile(token.NewFileSet(), file, nil, parser.ImportsOnly)
		if err != nil {
			t.Fatal(err)
		}
		for _, imported := range parsed.Imports {
			path := strings.Trim(imported.Path.Value, `"`)
			if strings.HasPrefix(path, "github.com/Tencent/WeKnora/internal/") &&
				!strings.HasPrefix(path, "github.com/Tencent/WeKnora/internal/platform/") {
				t.Fatalf("%s imports WeKnora host runtime package %s", file, path)
			}
		}
	}
}
