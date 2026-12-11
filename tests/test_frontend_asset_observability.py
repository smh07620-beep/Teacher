import unittest
from unittest.mock import patch

from flask import Flask

from teacher_app.frontend import assets


class FrontendAssetObservabilityTests(unittest.TestCase):
    def _app(self):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="asset-test")

        @app.get("/internal")
        def home():
            return "<html><body><main>home</main></body></html>"

        @app.get("/system")
        def system_page():
            return "<html><body><script defer src=\"/shared-core.js\"></script><script defer src=\"/system-admin.js\"></script></body></html>"

        assets.register_pgy_frontend(app)
        return app




if __name__ == "__main__":
    unittest.main()
