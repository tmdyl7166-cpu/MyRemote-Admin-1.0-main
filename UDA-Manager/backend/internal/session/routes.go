package session

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	sessions := api.Group("/sessions")
	sessions.POST("", func(c *gin.Context) {
		c.JSON(201, gin.H{"id": "sess-1", "status": "pending"})
	})
	sessions.GET("/:id", func(c *gin.Context) {
		c.JSON(200, gin.H{"id": c.Param("id"), "status": "active"})
	})
	sessions.DELETE("/:id", func(c *gin.Context) {
		c.JSON(200, gin.H{"ok": true})
	})
}