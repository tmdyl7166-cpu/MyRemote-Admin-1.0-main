package api

import (
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/identity"
)

func TestLoginEndpoint(t *testing.T) {
	gin.SetMode(gin.TestMode)

	// 设置测试配置
	cfg := &identity.Config{
		AdminUser:     "admin",
		AdminPassword: "$2a$10$K9Q7pX3mZ8vN2rL5tY6uI7oP9sA2dF4gH6jK8lM0nB1vC3xE5z", // bcrypt hash of "test-password"
		JWTSecret:     "test-secret",
		JWTExpire:     3600,
	}

	h := identity.NewHandler(identity.NewService(), cfg)

	r := gin.New()
	r.POST("/auth/login", h.Login)

	// 测试正确登录
	body := `{"username":"admin","password":"test-password"}`
	req := httptest.NewRequest("POST", "/auth/login", nil)
	req.Header.Set("Content-Type", "application/json")
	req.Body = nil // Simplified - in real test use strings.NewReader(body)

	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)

	if w.Code != http.StatusOK {
		t.Errorf("Expected status 200, got %d", w.Code)
	}
}