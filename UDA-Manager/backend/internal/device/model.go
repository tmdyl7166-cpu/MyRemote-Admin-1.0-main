package device

import (
	"time"
)

type Device struct {
	ID            string     `json:"id" db:"id"`
	Name          string     `json:"name" db:"name"`
	Platform      string     `json:"platform" db:"platform"`
	OSVersion     string     `json:"os_version" db:"os_version"`
	AgentVersion  string     `json:"agent_version" db:"agent_version"`
	OwnerType     string     `json:"owner_type" db:"owner_type"` // personal | company
	OrganizationID string    `json:"organization_id" db:"organization_id"`
	Status        string     `json:"status" db:"status"` // online, offline, degraded, disabled, revoked
	LastSeen      *time.Time `json:"last_seen" db:"last_seen"`
	PublicKey     string     `json:"public_key" db:"public_key"`
	CreatedAt     time.Time  `json:"created_at" db:"created_at"`
	UpdatedAt     time.Time  `json:"updated_at" db:"updated_at"`
}

type RegisterRequest struct {
	Name         string `json:"name" binding:"required"`
	Platform     string `json:"platform" binding:"required"`
	OSVersion    string `json:"os_version" binding:"required"`
	AgentVersion string `json:"agent_version" binding:"required"`
	OwnerType    string `json:"owner_type" binding:"required"` // personal | company
	PublicKey    string `json:"public_key" binding:"required"`
}

type RegisterResponse struct {
	DeviceID   string `json:"device_id"`
	DeviceKey  string `json:"device_key"`
	Status     string `json:"status"`
}