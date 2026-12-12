"""Web-only DSA startup with shared configuration, logging, and frontend setup."""

from __future__ import annotations

import logging
import sys
from collections.abc import Sequence

import uvicorn

from ai_stock.config import get_config
from ai_stock.logging_config import setup_logging
from ai_stock.utils.sanitize import sanitize_diagnostic_text
from ai_stock.webui_frontend import prepare_webui_frontend_assets

logger = logging.getLogger(__name__)


def _setup_bootstrap_logging() -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(
        isinstance(handler, logging.StreamHandler) and handler.stream is sys.stderr for handler in root.handlers
    ):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        root.addHandler(handler)


def main(argv: Sequence[str] | None = None) -> int:
    """Start only the Web/API server; configuration comes from environment/.env."""
    _setup_bootstrap_logging()
    arguments = argv if argv is not None else sys.argv[1:]
    if arguments:
        logger.error(
            "DSA command-line analysis and scheduler modes have been removed. "
            "Start python -m ai_stock.web_server without arguments; configure WEBUI_HOST and API_PORT in .env."
        )
        return 2

    try:
        config = get_config()
        try:
            setup_logging(
                log_prefix="stock_analysis",
                debug=config.log_level.upper() == "DEBUG",
                log_dir=config.log_dir,
            )
        except OSError as exc:
            logger.warning(
                "File logging initialization failed; falling back to console logging: %s",
                sanitize_diagnostic_text(str(exc)),
            )

        for warning in config.validate():
            logger.warning(warning)
        if config.webui_host in {"0.0.0.0", "::", "[::]", "*"}:
            logger.warning(
                "WEBUI_HOST=%s binds the Web UI to a public interface without built-in "
                "authentication. Use a trusted network or an authenticated reverse proxy.",
                config.webui_host,
            )
        if not prepare_webui_frontend_assets():
            logger.warning(
                "Frontend static assets are not ready; the API will start but the Web page may be unavailable."
            )
        logger.info("Starting DSA Web: http://%s:%s", config.webui_host, config.webui_port)
        uvicorn.run(
            "ai_stock_api.app:app",
            host=config.webui_host,
            port=config.webui_port,
            log_level=config.log_level.lower(),
            log_config=None,
        )
        return 0
    except KeyboardInterrupt:
        logger.info("DSA Web stopped")
        return 0
    except Exception as exc:
        logger.exception("DSA Web startup failed: %s", sanitize_diagnostic_text(str(exc)))
        return 1


if __name__ == "__main__":
    sys.exit(main())
