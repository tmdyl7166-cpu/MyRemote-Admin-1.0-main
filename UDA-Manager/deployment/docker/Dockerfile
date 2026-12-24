FROM golang:1.21-alpine AS builder
WORKDIR /app
COPY backend/go.mod backend/go.sum ./
RUN go mod download
COPY backend ./backend
WORKDIR /app/backend
RUN CGO_ENABLED=0 go build -o /bin/api ./cmd/api

FROM alpine:3.18
RUN apk --no-cache add ca-certificates
WORKDIR /
COPY --from=builder /bin/api /bin/api
EXPOSE 8080
CMD ["/bin/api"]