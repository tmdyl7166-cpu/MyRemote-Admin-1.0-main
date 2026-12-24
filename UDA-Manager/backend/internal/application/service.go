package application

import (
	"fmt"

	"github.com/shice0200-ux/UDA-Manager/backend/pkg/db"
)

type Application struct {
	ID      int    `json:"id" db:"id"`
	AppID   string `json:"app_id" db:"app_id"`
	Name    string `json:"name" db:"name"`
	Status  string `json:"status" db:"status"`
	Created string `json:"created_at" db:"created_at"`
}

type Service struct{}

func NewService() *Service {
	return &Service{}
}

func (s *Service) List() ([]Application, error) {
	rows, err := db.DB.Query(`SELECT id, app_id, name, status, created_at FROM applications ORDER BY id`)
	if err != nil {
		return nil, fmt.Errorf("query applications: %w", err)
	}
	defer rows.Close()
	var list []Application
	for rows.Next() {
		var a Application
		if err := rows.Scan(&a.ID, &a.AppID, &a.Name, &a.Status, &a.Created); err != nil {
			return nil, err
		}
		list = append(list, a)
	}
	return list, nil
}

func (s *Service) Create(appID, name string) (*Application, error) {
	var a Application
	err := db.DB.QueryRow(`INSERT INTO applications (app_id, name, status, created_at) VALUES ($1, $2, 'active', NOW()) RETURNING id, app_id, name, status, created_at`, appID, name).Scan(&a.ID, &a.AppID, &a.Name, &a.Status, &a.Created)
	if err != nil {
		return nil, fmt.Errorf("create application: %w", err)
	}
	return &a, nil
}