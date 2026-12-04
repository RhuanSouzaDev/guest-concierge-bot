"""Hook PreToolUse: impede o Claude de editar arquivos .env (guardam as chaves). .env.example é liberado."""

import json
import sys
from pathlib import Path

sys.stderr.reconfigure(encoding="utf-8")
name = Path(json.load(sys.stdin).get("tool_input", {}).get("file_path", "")).name
if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
    print(f"Bloqueado: {name} guarda segredos. Edite-o você mesmo.", file=sys.stderr)
    sys.exit(2)
