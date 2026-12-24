package config

import (
	"os"
	"time"
)

type Config struct {
	ServerAddr    string
	DatabaseURL   string
	JWTSecret     string
	JWTExpire     time.Duration
	AdminUser     string
	AdminPassword string
	EnrollmentToken string
	RedisAddr     string
	MinIOEndpoint string
	MinIOAccessKey string
	MinIOSecretKey  string
	MinIOBucket     string
	TurnServer      string
	TurnSecret      string
	LogLevel        string
}

func Load() *Config {
	return &Config{
		ServerAddr:        getEnv("UDA_API_ADDR", ":8080"),
		DatabaseURL:       getEnv("UDA_DATABASE_URL", "postgres://uda:uda@localhost:5432/uda?sslmode=disable"),
		JWTSecret:         getEnv("UDA_JWT_SECRET", "DEV_ONLY_CHANGE_THIS_SECRET"),
		JWTExpire:         getDurationEnv("UDA_JWT_EXPIRE", 12*time.Hour),
		AdminUser:         getEnv("UDA_ADMIN_USER", "admin"),
		AdminPassword:     getEnv("UDA_ADMIN_PASSWORD", ""),
		EnrollmentToken:   getEnv("UDA_ENROLLMENT_TOKEN", "DEV_ENROLLMENT_TOKEN"),
		RedisAddr:         getEnv("UDA_REDIS_ADDR", "localhost:6379"),
		MinIOEndpoint:     getEnv("UDA_MINIO_ENDPOINT", "localhost:9000"),
		MinIOAccessKey:    getEnv("UDA_MINIO_ACCESS_KEY", "minioadmin"),
		MinIOSecretKey:    getEnv("UDA_MINIO_SECRET_KEY", "minioadmin"),
		MinIOBucket:       getEnv("UDA_MINIO_BUCKET", "uda"),
		TurnServer:        getEnv("UDA_TURN_SERVER", ""),
		TurnSecret:        getEnv("UDA_TURN_SECRET", ""),
		LogLevel:          getEnv("UDA_LOG_LEVEL", "info"),
	}
}

func getEnv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func getDurationEnv(key string, def time.Duration) time.Duration {
	return def
}