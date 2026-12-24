"""Launch the upstream ASGI app with a disposable local-only configuration."""
import os
from pathlib import Path
import sys
import tempfile

backend = Path.cwd()
sys.path[:0] = [str(backend), str(backend / "tests")]
from _replay_fixture import REPLAY_MODEL_BLOCK, build_config_yaml, prepare_hermetic_extras
import uvicorn

home = Path(tempfile.mkdtemp())
cfg = home / "config.yaml"
cfg.write_text(build_config_yaml(model_block=REPLAY_MODEL_BLOCK, home=home) + """
plugins:
  - name: notebook-preview
    use: deerflow_extension_notebook_preview:install
    required: true
""")
os.environ.update(
    DEER_FLOW_HOME=str(home),
    DEER_FLOW_CONFIG_PATH=str(cfg),
    DEER_FLOW_EXTENSIONS_CONFIG_PATH=str(prepare_hermetic_extras(home)),
    GATEWAY_CORS_ORIGINS="http://localhost:3000",
    DEERFLOW_REPLAY_FIXTURE=str(backend / "tests/fixtures/replay/write_read_file.ultra.json"),
)
uvicorn.run("app.gateway.app:app", host="127.0.0.1", port=8001)
