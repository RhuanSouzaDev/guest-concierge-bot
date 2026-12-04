"""Hook PostToolUse: formata e corrige com ruff o .py que o Claude acabou de editar.

Sai com código 2 (mostrando os erros ao Claude) se sobrar problema que o ruff não corrige sozinho.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.stderr.reconfigure(encoding="utf-8")
path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
if not path.endswith(".py"):
    sys.exit(0)

ruff = Path(sys.executable).with_name("ruff.exe" if sys.platform == "win32" else "ruff")
subprocess.run([ruff, "format", "--quiet", path], check=False)
result = subprocess.run(
    [ruff, "check", "--fix", "--quiet", path], capture_output=True, text=True, check=False
)
if result.returncode != 0:
    print(result.stdout or result.stderr, file=sys.stderr)
    sys.exit(2)
