package authorization

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	s := NewService()
	h := NewHandler(s, cfg)

	api := r.Group("/api/v1")
	authz := api.Group("/authorization")
	authz.POST("/requests", h.RequestGrant)
	authz.POST("/requests/:request_id/decide", h.DecideGrant)
	authz.POST("/revoke", h.RevokeGrant)
	authz.GET("/devices/:device_id/permissions/:permission", h.CheckGrant)
}