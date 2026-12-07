import os
import tempfile

# Keep test runs out of the real audit database (must be set before `app` is imported).
os.environ.setdefault("DATABASE_PATH", os.path.join(tempfile.mkdtemp(prefix="orca_test_"), "audit.db"))
