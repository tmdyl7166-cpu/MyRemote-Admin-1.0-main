package main

import (
	"log"
	"os"

	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/identity"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/device"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/authorization"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/application"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/gateway"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/audit"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/organization"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/session"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/screen"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/transfer"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/update"
	"github.com/shice0200-ux/UDA-Manager/backend/internal/notification"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/db"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func main() {
	cfg := config.Load()
	log.SetFlags(log.LstdFlags | log.Lshortfile)

	if err := db.Init(cfg.DatabaseURL); err != nil {
		log.Fatalf("failed to init database: %v", err)
	}
	defer db.Close()

	r := gin.Default()

	// 注册各模块路由
	identity.SetupRoutes(r, cfg)
	organization.SetupRoutes(r, cfg)
	device.SetupRoutes(r, cfg)
	authorization.SetupRoutes(r, cfg)
	application.SetupRoutes(r, cfg)
	gateway.SetupRoutes(r, cfg)
	session.SetupRoutes(r, cfg)
	screen.SetupRoutes(r, cfg)
	transfer.SetupRoutes(r, cfg)
	audit.SetupRoutes(r, cfg)
	update.SetupRoutes(r, cfg)
	notification.SetupRoutes(r, cfg)

	// 健康检查
	r.GET("/health", func(c *gin.Context) {
		c.JSON(200, gin.H{"status": "ok", "version": "1.0.0"})
	})

	addr := os.Getenv("UDA_API_ADDR")
	if addr == "" {
		addr = ":8080"
	}
	log.Printf("UDA Manager API starting on %s", addr)
	if err := r.Run(addr); err != nil {
		log.Fatalf("failed to start server: %v", err)
	}
}