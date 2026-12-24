package notification

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	notify := api.Group("/notifications")
	notify.GET("", func(c *gin.Context) {
		c.JSON(200, gin.H{"notifications": []interface{}{}})
	})
	notify.POST("", func(c *gin.Context) {
		c.JSON(202, gin.H{"queued": true})
	})
}