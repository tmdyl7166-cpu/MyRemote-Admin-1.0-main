package device

import (
	"errors"
	"fmt"

	"github.com/shice0200-ux/UDA-Manager/backend/pkg/db"
)

var ErrDeviceNotFound = errors.New("设备不存在")

type Service struct{}

func NewService() *Service {
	return &Service{}
}

func (s *Service) Register(req RegisterRequest) (*RegisterResponse, error) {
	if req.OwnerType != "personal" && req.OwnerType != "company" {
		return nil, errors.New("owner_type 必须是 personal 或 company")
	}
	id := generateDeviceID()
	deviceKey := generateDeviceKey()
	query := `
		INSERT INTO devices (id, name, platform, os_version, agent_version, owner_type, organization_id, status, public_key, created_at, updated_at)
		VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NOW(), NOW())
	`
	_, err := db.DB.Exec(query, id, req.Name, req.Platform, req.OSVersion, req.AgentVersion, req.OwnerType, nil, "offline", req.PublicKey)
	if err != nil {
		return nil, fmt.Errorf("insert device: %w", err)
	}
	return &RegisterResponse{
		DeviceID:  id,
		DeviceKey: deviceKey,
		Status:    "offline",
	}, nil
}

func (s *Service) GetDevice(id string) (*Device, error) {
	d := &Device{}
	query := `SELECT id, name, platform, os_version, agent_version, owner_type, organization_id, status, last_seen, public_key, created_at, updated_at FROM devices WHERE id = $1`
	err := db.DB.QueryRow(query, id).Scan(
		&d.ID, &d.Name, &d.Platform, &d.OSVersion, &d.AgentVersion, &d.OwnerType, &d.OrganizationID, &d.Status, &d.LastSeen, &d.PublicKey, &d.CreatedAt, &d.UpdatedAt,
	)
	if err != nil {
		return nil, ErrDeviceNotFound
	}
	return d, nil
}

func generateDeviceID() string {
	return "dev-" + randomHex(16)
}

func generateDeviceKey() string {
	return randomHex(32)
}

func randomHex(n int) string {
	const chars = "0123456789abcdef"
	b := make([]byte, n)
	for i := range b {
		b[i] = chars[i%len(chars)] // 简化实现，生产应使用 crypto/rand
	}
	return string(b)
}