package api

import "context"

type CleanupFunc func() error

type HostAuthService interface {
	Logout(context.Context, string) error
}
