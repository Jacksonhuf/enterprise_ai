package main

import (
	"go/parser"
	"go/token"
	"path/filepath"
	"strings"
	"testing"
)

// cognara-server must not import WeKnora host packaging (dig container, Gin
// host session diversion, upstream types/interfaces used only for cmd/server).
func TestCognaraServerHasNoWeKnoraHostImports(t *testing.T) {
	files, err := filepath.Glob("*.go")
	if err != nil {
		t.Fatal(err)
	}
	forbidden := []string{
		"github.com/Tencent/WeKnora/internal/platform/adapters/host",
		"github.com/Tencent/WeKnora/internal/container",
		"github.com/Tencent/WeKnora/internal/handler",
		"github.com/Tencent/WeKnora/internal/router",
		"github.com/Tencent/WeKnora/internal/types",
		"github.com/Tencent/WeKnora/internal/types/interfaces",
		"go.uber.org/dig",
		"github.com/gin-gonic/gin",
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
				if path == prefix || strings.HasPrefix(path, prefix+"/") {
					t.Fatalf("%s imports host-coupled package %s", file, path)
				}
			}
		}
	}
}
