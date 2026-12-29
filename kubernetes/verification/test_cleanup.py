"""Exercise the reviewed Chapter 008 cleanup block with a Bash fixture only."""
import re
import subprocess
from pathlib import Path

chapter = next((Path(__file__).resolve().parents[1] / "chapters").glob("008*"))
block = re.search(r'```bash\n(current_uid=.*?)\n```', chapter.read_text(encoding="utf8"), re.S)[1]
fixture = """
ns_uid=original
k8lab() {
  if [[ "$*" == *jsonpath* ]]; then
    case "$mode" in changed) echo other;; empty) ;; error) return 1;; *) echo original;; esac
  elif [[ $1 == delete ]]; then
    echo delete
    [[ $mode != delete-fail ]]
  else
    echo read
    [[ $mode != read-fail ]]
  fi
}
"""
for mode in ('match','changed','empty','error','delete-fail','read-fail'):
    result = subprocess.run(['bash','-c', 'mode='+mode+'\n'+fixture+block], capture_output=True, text=True)
    if (result.returncode == 0) != (mode == 'match'):
        raise ValueError(mode)
    if ('delete' in result.stdout) != (mode in ('match','delete-fail','read-fail')):
        raise ValueError(mode)
    if ('read' in result.stdout) != (mode in ('match','read-fail')):
        raise ValueError(mode)
print("6 cleanup mock cases passed")
