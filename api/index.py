import sys
from pathlib import Path

# Add project root to sys.path so run_all and modules resolve cleanly
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from run_all import create_app

# Vercel looks for the WSGI/ASGI 'app' attribute in api/index.py
app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
