import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./agentguard.db")
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
MAX_WORKERS = int(os.getenv("AGENTGUARD_WORKERS", "4"))
REQUEST_TIMEOUT = float(os.getenv("AGENTGUARD_TIMEOUT", "60"))
# Run fails the regression gate if the pass rate drops by more than this (absolute, 0-1).
REGRESSION_TOLERANCE = float(os.getenv("REGRESSION_TOLERANCE", "0.0"))
