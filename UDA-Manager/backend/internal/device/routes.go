package device

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	s := NewService()
	h := NewHandler(s, cfg)

	api := r.Group("/api/v1")
	devices := api.Group("/devices")
	devices.POST("/register", h.Register)
	devices.GET("/:id", h.GetDevice)
	devices.POST("/heartbeat", h.Heartbeat)
	devices.GET("", h.ListDevices)
}