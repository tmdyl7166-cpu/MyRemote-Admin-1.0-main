package audit

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	audit := api.Group("/audit")
	audit.GET("/events", func(c *gin.Context) {
		c.JSON(200, gin.H{"events": []interface{}{}, "total": 0})
	})
}