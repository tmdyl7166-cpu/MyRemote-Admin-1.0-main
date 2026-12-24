package gateway

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	gw := api.Group("/gateway")
	gw.POST("/heartbeat", func(c *gin.Context) {
		c.JSON(200, gin.H{"ok": true})
	})
	gw.POST("/message", func(c *gin.Context) {
		c.JSON(200, gin.H{"routed": true})
	})
}