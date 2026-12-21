package server

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"

	v1beta1 "github.com/agentscope-ai/AgentTeams/agentteams-controller/api/v1beta1"
	authpkg "github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/auth"
	corev1 "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/resource"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/controller/controllerutil"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

// Run from agentteams-controller. This starts an isolated API server, not a
// kubelet. Injected status values are explicit fixtures, never memory pressure.
func TestWorkerProbe(t *testing.T) {
	must := func(e error) {
		t.Helper()
		if e != nil {
			t.Fatal(e)
		}
	}
	env := &envtest.Environment{CRDDirectoryPaths: []string{"../../config/crd/workers.agentteams.io.yaml", "../../config/crd/managers.agentteams.io.yaml"}, ErrorIfCRDPathMissing: true}
	cfg, e := env.Start()
	must(e)
	defer func() { must(env.Stop()) }()
	scheme := newProjectTestScheme(t)
	must(corev1.AddToScheme(scheme))
	c, e := client.New(cfg, client.Options{Scheme: scheme})
	must(e)
	ctx := context.Background()
	meta := func(name string) metav1.ObjectMeta {
		return metav1.ObjectMeta{Name: name, Namespace: "default", Labels: map[string]string{v1beta1.LabelController: "local"}}
	}
	worker := &v1beta1.Worker{ObjectMeta: meta("dev")}
	worker.Spec.Model = "demo"
	must(c.Create(ctx, worker))
	mw := authpkg.NewMiddleware(&roleAuthenticator{identity: &authpkg.CallerIdentity{Role: authpkg.RoleAdmin, Username: "tester"}}, nil, authpkg.NewAuthorizer(), c, "default")
	srv := httptest.NewServer(NewHTTPServer(":0", ServerDeps{Client: c, APIReader: c, Namespace: "default", ControllerName: "local", KubeMode: "incluster", ContainerPrefix: "custom-", AuthMw: mw}).Mux)
	defer srv.Close()
	create := func(size string) *corev1.Pod {
		p := &corev1.Pod{ObjectMeta: meta("custom-dev")}
		p.Spec.Containers = []corev1.Container{{Name: "worker", Image: "example.invalid/worker:v1", Resources: corev1.ResourceRequirements{Limits: corev1.ResourceList{corev1.ResourceMemory: resource.MustParse(size)}}}}
		must(controllerutil.SetControllerReference(worker, p, scheme))
		must(c.Create(ctx, p))
		return p
	}
	p := create("2Gi")
	set := func(reason string, code int32, restart bool) {
		s := corev1.ContainerStatus{Name: "worker", Image: "example.invalid/worker:v1", ImageID: "demo"}
		if reason != "" {
			s.State.Terminated = &corev1.ContainerStateTerminated{Reason: reason, ExitCode: code, FinishedAt: metav1.NewTime(time.Unix(1700000000, 0))}
		}
		if restart || reason == "" {
			if reason != "" {
				s.RestartCount = 1
				s.LastTerminationState = s.State
			}
			s.State = corev1.ContainerState{Running: &corev1.ContainerStateRunning{StartedAt: metav1.NewTime(time.Unix(1700000010, 0))}}
		}
		p.Status.ContainerStatuses = []corev1.ContainerStatus{s}
		must(c.Status().Update(ctx, p))
	}
	read := func(stage, state, reason string, limit int64) {
		ok := 0
		for i := 0; i < 20; i++ {
			req, e := http.NewRequest("GET", srv.URL+"/api/v1/monitoring?worker=dev&limit=1", nil)
			must(e)
			req.Header.Set("Authorization", "Bearer test")
			res, e := srv.Client().Do(req)
			must(e)
			data, e := io.ReadAll(res.Body)
			must(e)
			must(res.Body.Close())
			if res.StatusCode != 200 || res.Header.Get("Cache-Control") != "no-store" {
				t.Fatalf("%d %s", res.StatusCode, data)
			}
			t.Logf("trial %s %d %s", stage, i+1, data)
			if i == 0 {
				t.Logf("%s %s", stage, data)
				if d := os.Getenv("OUTPUT"); d != "" {
					must(os.WriteFile(d+"/"+stage+".json", data, 0644))
				}
			}
			var got struct {
				Items []struct {
					MatchedWorker string
					Metrics       *struct {
						State            string
						MemoryLimitBytes int64
						LastExit         *struct {
							Reason, FinishedAt string
							MemoryLimitBytes   *int64
							ExitCode           int
						}
					}
				}
			}
			must(json.Unmarshal(data, &got))
			if len(got.Items) != 1 || got.Items[0].MatchedWorker != "dev" {
				continue
			}
			m := got.Items[0].Metrics
			if m == nil || m.State != state || m.MemoryLimitBytes != limit {
				continue
			}
			x := m.LastExit
			if reason == "" && x == nil || x != nil && reason != "" && x.Reason == reason && x.FinishedAt == "2023-11-14T22:13:20Z" && x.MemoryLimitBytes == nil && x.ExitCode == 137 {
				ok++
			}
		}
		t.Logf("checks %s %d/20", stage, ok)
		if ok != 20 {
			t.Errorf("%s %d/20", stage, ok)
		}
	}
	set("OOMKilled", 137, false)
	read("stopped", "terminated", "OOMKilled", 2<<30)
	set("OOMKilled", 137, true)
	read("restarted", "running", "OOMKilled", 2<<30)
	set("Error", 137, true)
	read("control", "running", "Error", 2<<30)
	old := p.UID
	must(c.Delete(ctx, p, client.GracePeriodSeconds(0)))
	p = create("8Gi")
	if old == p.UID {
		t.Fatal(fmt.Errorf("Pod UID unchanged"))
	}
	set("", 0, true)
	read("replacement", "running", "", 8<<30)
}
