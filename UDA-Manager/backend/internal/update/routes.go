package update

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	update := api.Group("/updates")
	update.GET("/check", func(c *gin.Context) {
		c.JSON(200, gin.H{"update_available": false, "latest_version": "1.0.0"})
	})
	update.GET("/releases", func(c *gin.Context) {
		c.JSON(200, gin.H{"releases": []interface{}{}})
	})
}