package organization

import (
	"fmt"

	"github.com/shice0200-ux/UDA-Manager/backend/pkg/db"
)

type Organization struct {
	ID        int    `json:"id" db:"id"`
	Name      string `json:"name" db:"name"`
	PolicyID  int    `json:"policy_id" db:"policy_id"`
	CreatedAt string `json:"created_at" db:"created_at"`
}

type Service struct{}

func NewService() *Service {
	return &Service{}
}

func (s *Service) List() ([]Organization, error) {
	rows, err := db.DB.Query(`SELECT id, name, policy_id, created_at FROM organizations ORDER BY id`)
	if err != nil {
		return nil, fmt.Errorf("query organizations: %w", err)
	}
	defer rows.Close()
	var list []Organization
	for rows.Next() {
		var o Organization
		if err := rows.Scan(&o.ID, &o.Name, &o.PolicyID, &o.CreatedAt); err != nil {
			return nil, err
		}
		list = append(list, o)
	}
	return list, nil
}

func (s *Service) Create(name string) (*Organization, error) {
	var o Organization
	err := db.DB.QueryRow(`INSERT INTO organizations (name, created_at) VALUES ($1, NOW()) RETURNING id, name, created_at`, name).Scan(&o.ID, &o.Name, &o.CreatedAt)
	if err != nil {
		return nil, fmt.Errorf("create organization: %w", err)
	}
	return &o, nil
}