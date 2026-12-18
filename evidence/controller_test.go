package server

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"strings"
	"sync/atomic"
	"testing"

	authpkg "github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/auth"
	"github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/oss"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

// Only the split-write case fails the first task PUT after the project commit.
type cancelStorage struct {
	*oss.MinIOClient
	failTask atomic.Bool
}

func (s *cancelStorage) PutObject(ctx context.Context, key string, data []byte) error {
	if strings.Contains(key, "/shared/tasks/") && s.failTask.Swap(false) {
		return errors.New("injected task write failure")
	}
	return s.MinIOClient.PutObject(ctx, key, data)
}

func TestLeaderCancellationHTTP(t *testing.T) {
	endpoint := os.Getenv("PROBE_S3")
	if !strings.HasPrefix(endpoint, "127.0.0.1:") {
		t.Fatal("local storage required")
	}
	store := &cancelStorage{MinIOClient: oss.NewMinIOClient(oss.Config{
		Endpoint: "http://" + endpoint, Bucket: "probe", StoragePrefix: "probe/probe",
		AccessKey: os.Getenv("MINIO_ROOT_USER"), SecretKey: os.Getenv("MINIO_ROOT_PASSWORD"),
	})}
	k := fake.NewClientBuilder().WithScheme(newProjectTestScheme(t)).WithRuntimeObjects(team("alpha")).Build()
	h := NewProjectHandler(k, "default", store)
	mux := http.NewServeMux()
	mux.HandleFunc("POST /api/v1/projects/{id}/tasks/{taskId}/cancel", func(w http.ResponseWriter, r *http.Request) {
		store.failTask.Store(r.URL.Query().Get("split") == "1")
		h.CancelTask(w, withCaller(r, &authpkg.CallerIdentity{Role: authpkg.RoleAdmin, Username: "operator"}))
	})
	leader := func(fn http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			fn(w, withCaller(r, &authpkg.CallerIdentity{Role: authpkg.RoleTeamLeader, Username: "lead", Team: "alpha"}))
		}
	}
	mux.HandleFunc("PUT /api/v1/projects/{id}/meta", leader(h.PutProjectMeta))
	mux.HandleFunc("PUT /api/v1/tasks/{id}/meta", leader(h.PutTaskMeta))
	srv := httptest.NewServer(mux)
	defer srv.Close()
	cmd := exec.CommandContext(t.Context(), "python", os.Getenv("PROBE_FILE"))
	cmd.Dir = os.Getenv("PROBE_ROOT")
	cmd.Env = append(os.Environ(), "AGENTTEAMS_CONTROLLER_URL="+srv.URL)
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	if err := cmd.Run(); err != nil {
		t.Fatal(err)
	}
}
