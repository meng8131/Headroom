package main

import (
	"strings"
	"testing"
)

func TestEmbeddedFrontendAndEngine(t *testing.T) {
	data, err := embeddedWeb.ReadFile("web/index.html")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(data), "Headroom") {
		t.Fatal("missing title in embedded index.html")
	}
}
