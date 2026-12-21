package server

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"

	authpkg "github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/auth"
)

// Reuse the contributor test file at both revisions. Only synthetic team data
// is used. Capture the HTTP results before the replacement is claimed.
func TestRetryProbe(t *testing.T) {
	dir := os.Getenv("OUTPUT")
	if dir == "" {
		t.Fatal("set OUTPUT to a new directory")
	}
	for trial := 1; trial <= 20; trial++ {
		h, store, leader, _ := taskPlanFixture(t)
		plan := taskPlanRequest{Nodes: []taskPlanNode{
			{ID: "analysis", AssignedTo: "worker-cr", Spec: "Assess", DependsOn: []string{}},
			{ID: "development", AssignedTo: "worker-cr", Spec: "Implement", DependsOn: []string{"analysis"}},
			{ID: "test_design", AssignedTo: "second-cr", Spec: "Design", DependsOn: []string{"analysis"}},
			{ID: "testing", AssignedTo: "second-cr", Spec: "Check build", DependsOn: []string{"development", "test_design"}},
			{ID: "review", AssignedTo: "worker-cr", Spec: "Review build", DependsOn: []string{"testing"}},
		}}
		if w := callPlan(h, leader, plan); w.Code != 200 {
			t.Fatal(w.Body.String())
		}
		id := func(step string) string { return taskPlanExecutionID("alpha", "main", step) }
		saved := map[string]string{}
		for _, node := range plan.Nodes[:3] {
			key := id(node.ID)
			saved[key] = submitPlannedCandidate(t, h, store, key, node.AssignedTo, node.Spec)
			if retryRecord(t, h, key)["status"] == "submitted" {
				acceptPlannedCandidate(t, h, leader, key, saved[key])
			}
		}
		old := id("testing")
		retryClaim(t, h, store, old)
		before := retryRecord(t, h, old)
		mux := retryExecutionMux(t, h, authpkg.RoleAdmin)

		srv := httptest.NewServer(mux)
		call := func(method, url, body string) (int, []byte) {
			req, err := http.NewRequest(method, srv.URL+"/api/v1/tasks/"+url+"?team=alpha", strings.NewReader(body))
			if err != nil {
				t.Fatal(err)
			}
			req.Header.Set("Authorization", "Bearer test")
			res, err := srv.Client().Do(req)
			if err != nil {
				t.Fatal(err)
			}
			defer res.Body.Close()
			b, err := io.ReadAll(res.Body)
			if err != nil {
				t.Fatal(err)
			}
			return res.StatusCode, b
		}
		snapshot := func(id, label string) {
			code, data := call("GET", id+"/meta", "")
			if code != 200 {
				t.Fatalf("%s: %d", id, code)
			}
			if trial == 1 {
				if err := os.WriteFile(dir+"/"+label+".json", data, 0600); err != nil {
					t.Fatal(err)
				}
			}
		}
		snapshot("main", "before")
		snapshot(old, "node")
		code, first := call("POST", old+"/retry-execution", retryExecutionBody)
		second, replay := call("POST", old+"/retry-execution", retryExecutionBody)
		snapshot("main", "after")
		var result struct{ ReplacementTaskID string }
		if code == 200 {
			if err := json.Unmarshal(first, &result); err != nil {
				t.Fatal(err)
			}
			snapshot(result.ReplacementTaskID, "replacement")
			if trial == 1 {
				if err := os.WriteFile(dir+"/receipt.json", first, 0600); err != nil {
					t.Fatal(err)
				}
			}
		}
		if code != second || string(first) != string(replay) {
			t.Fatal("response changed")
		}
		after := retryRecord(t, h, "main")
		stable := 0
		for k, v := range saved {
			if retryRecord(t, h, k)["submission_id"] == v {
				stable++
			}
		}
		oldStatus := coordinationString(retryRecord(t, h, old), "status")
		current := ""
		for _, raw := range after["tasks"].([]any) {
			node := raw.(map[string]any)
			if node["step_id"] == "testing" {
				current = coordinationString(node, "task_id")
			}
		}
		if before["status"] != "in_progress" || stable != 3 || len(after["tasks"].([]any)) != 5 {
			t.Fatal("bad control")
		}
		if code == 200 && (current != result.ReplacementTaskID || current == old || oldStatus != "revision") {
			t.Fatal("unexpected replacement")
		}
		if code != 200 && (code != 404 || current != old || oldStatus != "in_progress") {
			t.Fatalf("unexpected base state %d", code)
		}
		t.Log("row", fmt.Sprintf("%d,%d,%d,%d,%s,%d,%t", trial, code, second, stable, oldStatus, len(coordinationMap(after, "task_attempts")), current != old))
		srv.Close()
	}
}
