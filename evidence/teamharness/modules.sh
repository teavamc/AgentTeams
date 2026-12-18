#!/bin/bash
set -eu
export PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost
for f in plugins/tests/teamharness/{mcp/test_*.py,test_{pause_gate,pull_project,task_meta_commit,task_hierarchy,signal_emission,transition_validation,protocol_guard,attention_schema,attention_recipients_gaps,loop_budget}.py}; do
  PYTHONPATH="$PWD/shared/lib" python -m pytest -q --tb=short "$f"
done
for f in taskflow transition-table projectflow; do
  ruby "plugins/tests/teamharness/mcp/tools/test-$f.rb" || echo "Inspect $f in $PWD"
done
