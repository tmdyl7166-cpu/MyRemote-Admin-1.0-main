package authorization

import (
	"time"
)

// Permission 权限定义
type Permission struct {
	ID          int       `json:"id" db:"id"`
	Code        string    `json:"code" db:"code"`        // device.register, screen.share, input.control, ...
	Description string    `json:"description" db:"description"`
	CreatedAt   time.Time `json:"created_at" db:"created_at"`
}

// PermissionRequest 授权申请
type PermissionRequest struct {
	ID          int       `json:"id" db:"id"`
	DeviceID    string    `json:"device_id" db:"device_id"`
	AppID       string    `json:"app_id" db:"app_id"`
	Permission  string    `json:"permission" db:"permission"`
	Status      string    `json:"status" db:"status"` // NOT_REQUESTED, PENDING_USER_APPROVAL, GRANTED, DENIED, REVOKED, EXPIRED
	RequestedAt time.Time `json:"requested_at" db:"requested_at"`
	DecidedAt   *time.Time `json:"decided_at" db:"decided_at"`
	DecidedBy   string    `json:"decided_by" db:"decided_by"`
	ExpiresAt   *time.Time `json:"expires_at" db:"expires_at"`
}

// DeviceGrant 设备授权（有效授权记录）
type DeviceGrant struct {
	ID          int       `json:"id" db:"id"`
	DeviceID    string    `json:"device_id" db:"device_id"`
	Permission  string    `json:"permission" db:"permission"`
	Granted     bool      `json:"granted" db:"granted"`
	Source      string    `json:"source" db:"source"` // user, admin_revoke
	DecidedAt   time.Time `json:"decided_at" db:"decided_at"`
	ExpiresAt   *time.Time `json:"expires_at" db:"expires_at"`
}

// GrantStatus 常量
const (
	StatusNotRequested       = "NOT_REQUESTED"
	StatusPendingUserApproval = "PENDING_USER_APPROVAL"
	StatusGranted            = "GRANTED"
	StatusDenied             = "DENIED"
	StatusRevoked            = "REVOKED"
	StatusExpired            = "EXPIRED"
)

// GrantRequest 申请授权请求
type GrantRequest struct {
	DeviceID  string `json:"device_id" binding:"required"`
	AppID     string `json:"app_id" binding:"required"`
	Permission string `json:"permission" binding:"required"`
}

// RevokeRequest 撤销授权请求
type RevokeRequest struct {
	DeviceID  string `json:"device_id" binding:"required"`
	Permission string `json:"permission" binding:"required"`
}