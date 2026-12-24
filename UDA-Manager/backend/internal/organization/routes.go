package organization

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	s := NewService()
	h := NewHandler(s, cfg)

	api := r.Group("/api/v1")
	org := api.Group("/organizations")
	org.GET("", h.List)
	org.POST("", h.Create)
}