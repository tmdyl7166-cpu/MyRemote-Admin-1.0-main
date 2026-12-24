package screen

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	screen := api.Group("/screen")
	screen.POST("/stream", func(c *gin.Context) {
		c.JSON(200, gin.H{"stream_token": "", "ice_servers": []interface{}{}})
	})
	screen.GET("/capabilities/:device_id", func(c *gin.Context) {
		c.JSON(200, gin.H{"device_id": c.Param("device_id"), "screen_share": false})
	})
}