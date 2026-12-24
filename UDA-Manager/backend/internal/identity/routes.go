package identity

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	s := NewService()
	h := NewHandler(s, cfg)

	auth := r.Group("/api/v1")
	auth.POST("/auth/login", h.Login)
	auth.GET("/auth/me", AuthMiddleware(cfg.JWTSecret), h.Me)
}