package server

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"testing"

	authpkg "github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/auth"
	"github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/oss/ossfake"
)

// Install in a disposable Controller checkout. Only fixture setup, identity
// and backend storage are supplied here. Use production PUT and event handlers.
func TestProgressEventsProbe(t *testing.T) {
	store := ossfake.NewMemory()
	h := newProjectTestHandler(t, store, teamWithRoster("alpha-team"))
	worker := &authpkg.CallerIdentity{Role: authpkg.RoleWorker, Username: "alice", Team: "alpha-team"}
	mux := http.NewServeMux()
	mux.HandleFunc("POST /fixture", func(w http.ResponseWriter, r *http.Request) {
		var data struct{ Task, Project json.RawMessage }
		if err := json.NewDecoder(r.Body).Decode(&data); err != nil {
			http.Error(w, err.Error(), 400)
			return
		}
		for k, v := range map[string]json.RawMessage{taskMetaKey: data.Task, "teams/alpha-team/shared/projects/p1/meta.json": data.Project} {
			if err := store.PutObject(r.Context(), k, v); err != nil {
				http.Error(w, err.Error(), 500)
				return
			}
		}
		w.WriteHeader(204)
	})
	mux.HandleFunc("GET /api/v1/tasks/{id}/meta", func(w http.ResponseWriter, r *http.Request) { h.GetTaskMeta(w, withCaller(r, worker)) })
	mux.HandleFunc("PUT /api/v1/tasks/{id}/meta", func(w http.ResponseWriter, r *http.Request) { h.PutTaskMeta(w, withCaller(r, worker)) })
	mux.HandleFunc("GET /api/v1/projects/{id}/events", func(w http.ResponseWriter, r *http.Request) {
		h.GetProjectEvents(w, withCaller(r, &authpkg.CallerIdentity{Role: authpkg.RoleTeamLeader, Username: "alpha-lead", Team: "alpha-team"}))
	})
	srv := httptest.NewServer(mux)
	defer srv.Close()
	cmd := exec.Command("python", "-B", os.Getenv("PROGRESS_PROBE"), srv.URL, "10")
	cmd.Dir = os.Getenv("PROGRESS_TREE")
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	if err := cmd.Run(); err != nil {
		t.Fatal(err)
	}
}
