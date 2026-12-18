package server

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"runtime"
	"testing"
	"time"

	"github.com/agentscope-ai/AgentTeams/agentteams-controller/internal/oss/ossfake"
)

func TestRecoverySlotProbe(t *testing.T) {
	for _, old := range []int{0, 3840, 3841, 4095, 4096, 4097} {
		ctx := t.Context()
		store := ossfake.NewMemory()
		counted := &getCountingOSS{Memory: store}
		h := newProjectTestHandler(t, store)
		h.oss = counted
		key := func(group string, i int) string { return fmt.Sprintf("shared/tasks/%s%04d/meta.json", group, i) }
		seed := func(group string, n int) {
			body := []byte(`{"status":"completed"}`)
			if group == "new" && os.Getenv("LARGE") == "1" {
				prefix := []byte(`{"status":"completed","note":"`)
				body = append(append(prefix, bytes.Repeat([]byte("a"), 32768-len(prefix)-2)...), '"', '}')
			}
			for i := 0; i < n; i++ {
				if err := store.PutObject(ctx, key(group, i), body); err != nil {
					t.Fatal(err)
				}
			}
		}
		seed("old", old)
		scan := func(stage string) {
			var before, after runtime.MemStats
			runtime.ReadMemStats(&before)
			start := time.Now()
			h.recoverTaskNotifications(ctx)
			elapsed := time.Since(start)
			runtime.ReadMemStats(&after)
			if err := json.NewEncoder(os.Stdout).Encode(map[string]any{
				"rev": os.Getenv("REV"), "old": old, "stage": stage, "gets": counted.gets.Swap(0),
				"slots": len(h.settledTaskVersions), "elapsed_us": elapsed.Microseconds(),
				"allocated_bytes": after.TotalAlloc - before.TotalAlloc,
			}); err != nil {
				t.Fatal(err)
			}
		}
		scan("cold")
		scan("warm")
		for i := 0; i < old; i++ {
			if err := store.DeleteObject(ctx, key("old", i)); err != nil {
				t.Fatal(err)
			}
		}
		seed("new", 256)
		scan("replace")
		scan("unchanged1")
		scan("unchanged2")
	}
}
