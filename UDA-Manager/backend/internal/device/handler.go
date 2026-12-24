package device

import (
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/shice0200-ux/UDA-Manager/backend/pkg/config"
)

type Handler struct {
	service *Service
	cfg     *config.Config
}

func NewHandler(s *Service, cfg *config.Config) *Handler {
	return &Handler{service: s, cfg: cfg}
}

func (h *Handler) Register(c *gin.Context) {
	var req RegisterRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	resp, err := h.service.Register(req)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, resp)
}

func (h *Handler) GetDevice(c *gin.Context) {
	id := c.Param("id")
	d, err := h.service.GetDevice(id)
	if err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": ErrDeviceNotFound.Error()})
		return
	}
	c.JSON(http.StatusOK, d)
}

func (h *Handler) Heartbeat(c *gin.Context) {
	var req struct {
		DeviceID     string `json:"device_id" binding:"required"`
		DeviceKey    string `json:"device_key" binding:"required"`
		AgentVersion string `json:"agent_version"`
	}
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	// TODO: 验证 device_key 并更新 last_seen
	c.JSON(http.StatusOK, gin.H{"ok": true})
}

func (h *Handler) ListDevices(c *gin.Context) {
	// TODO: 分页查询设备列表
	c.JSON(http.StatusOK, gin.H{"devices": []interface{}{}})
}