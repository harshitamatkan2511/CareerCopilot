"""
Start both backend and frontend with a single command.
Usage: python start.py
"""
import subprocess
import sys
import os
import time
import webbrowser

os.chdir(os.path.dirname(os.path.abspath(__file__)))

backend = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "backend.main:app",
     "--reload", "--port", "8000",
     "--reload-exclude", "*.db",
     "--reload-exclude", "chroma_store/*",
     "--reload-exclude", "*.db-shm",
     "--reload-exclude", "*.db-wal"],
    creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
)

frontend = subprocess.Popen(
    [sys.executable, "-m", "streamlit", "run", "frontend/app.py",
     "--server.port", "8501", "--server.headless", "true"],
    creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
)

print("CareerCopilot started!")
print("  Backend:  http://localhost:8000")
print("  Frontend: http://localhost:8501")
print("\nOpening browser in 4 seconds...")
print("Press Ctrl+C to stop both servers.")

time.sleep(4)
webbrowser.open("http://localhost:8501")

try:
    backend.wait()
    frontend.wait()
except KeyboardInterrupt:
    print("\nShutting down...")
    backend.terminate()
    frontend.terminate()
