package db

import (
	"database/sql"
	"fmt"
	"log"

	_ "github.com/lib/pq"
)

var DB *sql.DB

func Init(databaseURL string) error {
	var err error
	DB, err = sql.Open("postgres", databaseURL)
	if err != nil {
		return fmt.Errorf("open database: %w", err)
	}
	if err = DB.Ping(); err != nil {
		return fmt.Errorf("ping database: %w", err)
	}
	log.Println("database connected")
	return nil
}

func Close() {
	if DB != nil {
		_ = DB.Close()
	}
}