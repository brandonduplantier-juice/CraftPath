"""Public WSGI entry point. Never accept in-game sessions on a shared host."""
import os
os.environ["DEPLOY_MODE"] = "public"
os.environ["MARKET_ACCESS_MODE"] = "off"

from app import app  # noqa: E402

# gunicorn looks for `app`; nothing else needed here.
if __name__ == "__main__":
    # local production-style run (still single-process)
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)
