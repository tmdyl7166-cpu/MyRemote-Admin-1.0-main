package transfer

import (
	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

func SetupRoutes(r *gin.Engine, cfg *config.Config) {
	api := r.Group("/api/v1")
	files := api.Group("/files")
	files.POST("/upload", func(c *gin.Context) {
		c.JSON(200, gin.H{"file_id": "file-1", "status": "uploaded"})
	})
	files.GET("/download/:file_id", func(c *gin.Context) {
		c.JSON(200, gin.H{"download_url": "", "file_id": c.Param("file_id")})
	})
	files.GET("/transfers", func(c *gin.Context) {
		c.JSON(200, gin.H{"transfers": []interface{}{}})
	})
}