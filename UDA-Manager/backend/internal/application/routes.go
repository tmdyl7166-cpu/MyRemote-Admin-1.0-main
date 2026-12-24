package application

import (
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	s := NewService()
	h := NewHandler(s, cfg)

	api := r.Group("/api/v1")
	apps := api.Group("/apps")
	apps.GET("", h.List)
	apps.POST("", h.Create)
	apps.GET("/:id/permissions", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"permissions": []interface{}{}})
	})
	apps.POST("/:id/permissions", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"ok": true})
	})
}