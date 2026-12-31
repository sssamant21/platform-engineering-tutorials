package lab87

import (
	"crypto/rand"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/gruntwork-io/terratest/modules/terraform"
)

func TestLease(t *testing.T) {
	for _, engine := range []string{"terraform", "tofu"} {
		t.Run(engine, func(t *testing.T) {
			for _, kv := range os.Environ() {
				k, _, _ := strings.Cut(kv, "=")
				if strings.HasPrefix(k, "TF_CLI_ARGS") || k == "TF_DATA_DIR" || k == "TF_WORKSPACE" {
					t.Setenv(k, "")
				}
			}
			t.Setenv("CHECKPOINT_DISABLE", "1")
			var id [8]byte
			if _, err := rand.Read(id[:]); err != nil {
				t.Fatal(err)
			}
			run := fmt.Sprintf("iac087-%x", id)
			dir := t.TempDir()
			src, err := os.ReadFile("module/main.tf")
			if err != nil {
				t.Fatal(err)
			}
			if err = os.WriteFile(filepath.Join(dir, "main.tf"), src, 0600); err != nil {
				t.Fatal(err)
			}
			opts := &terraform.Options{TerraformBinary: engine, TerraformDir: dir, Vars: map[string]interface{}{"run_id": run}, NoColor: true}
			terraform.Init(t, opts)
			t.Cleanup(func() {
				if _, err := terraform.DestroyE(t, opts); err != nil {
					t.Errorf("destroy: %v", err)
					return
				}
				cmd := exec.Command(engine, "state", "list")
				cmd.Dir = dir
				out, err := cmd.Output()
				if err != nil || len(strings.TrimSpace(string(out))) != 0 {
					t.Errorf("state not verified empty: %v %q", err, out)
				}
			})
			terraform.Apply(t, opts)
			if got := terraform.Output(t, opts, "owner_run"); got != run {
				t.Errorf("ownership mismatch: %q", got)
			}
		})
	}
}
