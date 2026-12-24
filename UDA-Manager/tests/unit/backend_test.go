package unit

import (
	"testing"

	"github.com/shice0200-ux/UDA-Manager/backend/internal/identity"
)

func TestHashAndCheckPassword(t *testing.T) {
	hash, err := identity.HashPassword("test-password-123")
	if err != nil {
		t.Fatalf("HashPassword failed: %v", err)
	}
	if hash == "test-password-123" {
		t.Fatal("Hash should not equal plaintext")
	}
	if !identity.CheckPassword("test-password-123", hash) {
		t.Fatal("CheckPassword should return true for correct password")
	}
	if identity.CheckPassword("wrong-password", hash) {
		t.Fatal("CheckPassword should return false for wrong password")
	}
}

func TestGenerateAndParseToken(t *testing.T) {
	secret := "test-secret-key"
	token, err := identity.GenerateToken("admin", "admin", secret, 3600)
	if err != nil {
		t.Fatalf("GenerateToken failed: %v", err)
	}
	if token == "" {
		t.Fatal("Token should not be empty")
	}

	claims, err := identity.ParseToken(token, secret)
	if err != nil {
		t.Fatalf("ParseToken failed: %v", err)
	}
	if claims.Username != "admin" {
		t.Fatalf("Expected username admin, got %s", claims.Username)
	}
	if claims.Role != "admin" {
		t.Fatalf("Expected role admin, got %s", claims.Role)
	}
}

func TestParseInvalidToken(t *testing.T) {
	_, err := identity.ParseToken("invalid.token.string", "secret")
	if err == nil {
		t.Fatal("Expected error for invalid token")
	}
}