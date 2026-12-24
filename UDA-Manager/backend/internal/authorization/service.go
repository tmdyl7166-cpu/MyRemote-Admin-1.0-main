package authorization

import (
	"errors"
	"fmt"
	"time"

	"github.com/shice0200-ux/UDA-Manager/backend/pkg/db"
)

var ErrPermissionNotFound = errors.New("权限不存在")
var ErrGrantNotFound = errors.New("授权记录不存在")

type Service struct{}

func NewService() *Service {
	return &Service{}
}

func (s *Service) RequestGrant(req GrantRequest, userID string) (*PermissionRequest, error) {
	// 检查权限是否存在
	var permExists bool
	err := db.DB.QueryRow(`SELECT EXISTS(SELECT 1 FROM permissions WHERE code = $1)`, req.Permission).Scan(&permExists)
	if err != nil {
		return nil, fmt.Errorf("check permission: %w", err)
	}
	if !permExists {
		return nil, ErrPermissionNotFound
	}

	// 插入授权申请（状态 PENDING_USER_APPROVAL）
	pr := &PermissionRequest{
		DeviceID:   req.DeviceID,
		AppID:      req.AppID,
		Permission: req.Permission,
		Status:     StatusPendingUserApproval,
		RequestedAt: time.Now(),
	}
	query := `INSERT INTO permission_requests (device_id, app_id, permission, status, requested_at) VALUES ($1, $2, $3, $4, $5) RETURNING id`
	err = db.DB.QueryRow(query, pr.DeviceID, pr.AppID, pr.Permission, pr.Status, pr.RequestedAt).Scan(&pr.ID)
	if err != nil {
		return nil, fmt.Errorf("insert permission_request: %w", err)
	}
	return pr, nil
}

func (s *Service) DecideGrant(requestID int, decision bool, decidedBy string) error {
	tx, err := db.DB.Begin()
	if err != nil {
		return err
	}
	defer tx.Rollback()

	var pr PermissionRequest
	err = tx.QueryRow(`SELECT id, device_id, app_id, permission, status FROM permission_requests WHERE id = $1`, requestID).Scan(
		&pr.ID, &pr.DeviceID, &pr.AppID, &pr.Permission, &pr.Status,
	)
	if err != nil {
		return err
	}
	if pr.Status != StatusPendingUserApproval {
		return errors.New("授权申请不处于待决状态")
	}

	now := time.Now()
	status := StatusGranted
	if !decision {
		status = StatusDenied
	}
	_, err = tx.Exec(`UPDATE permission_requests SET status = $1, decided_at = $2, decided_by = $3 WHERE id = $4`,
		status, now, decidedBy, requestID)
	if err != nil {
		return err
	}

	if decision {
		// 写入设备授权表
		_, err = tx.Exec(`
			INSERT INTO device_grants (device_id, permission, granted, source, decided_at, expires_at)
			VALUES ($1, $2, $3, $4, $5, $6)
			ON CONFLICT (device_id, permission) DO UPDATE SET granted = $3, source = $4, decided_at = $5
		`, pr.DeviceID, pr.Permission, true, "user", now, nil)
		if err != nil {
			return err
		}
	}
	return tx.Commit()
}

func (s *Service) RevokeGrant(req RevokeRequest, userID string) error {
	now := time.Now()
	_, err := db.DB.Exec(`
		INSERT INTO device_grants (device_id, permission, granted, source, decided_at, expires_at)
		VALUES ($1, $2, $3, $4, $5, $6)
		ON CONFLICT (device_id, permission) DO UPDATE SET granted = $3, source = $4, decided_at = $5
	`, req.DeviceID, req.Permission, false, "admin_revoke", now, nil)
	if err != nil {
		return fmt.Errorf("revoke grant: %w", err)
	}
	return nil
}

func (s *Service) CheckGrant(deviceID, permission string) (bool, error) {
	var granted bool
	var expiresAt *time.Time
	err := db.DB.QueryRow(`SELECT granted, expires_at FROM device_grants WHERE device_id = $1 AND permission = $2`, deviceID, permission).Scan(&granted, &expiresAt)
	if err != nil {
		return false, ErrGrantNotFound
	}
	if !granted {
		return false, nil
	}
	if expiresAt != nil && expiresAt.Before(time.Now()) {
		return false, nil
	}
	return true, nil
}