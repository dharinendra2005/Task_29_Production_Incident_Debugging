"""Local entry point to run the OrderFlow API server."""

from app import create_app
from app.config import Config

cfg = Config()
app = create_app()

if __name__ == "__main__":
    app.run(host=cfg.app_host, port=cfg.app_port, debug=cfg.app_debug)
