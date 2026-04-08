from __future__ import annotations

import uvicorn

try:
    from ..env import app
except ImportError:
    from env import app


def main(host: str = "0.0.0.0", port: int = 8000) -> None:
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
