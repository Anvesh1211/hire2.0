import subprocess
import time
from pyngrok import conf, ngrok
from dotenv import load_dotenv
import os
import sys

load_dotenv(".env")

# Start streamlit
print("Starting Streamlit app...")
streamlit_process = subprocess.Popen(
    [sys.executable, "-m", "streamlit", "run", "frontend/app.py", "--server.port", "8501", "--server.address", "0.0.0.0"]
)

time.sleep(5)  # give it time to start

# Start ngrok
token = os.getenv("NGROK_AUTHTOKEN")
if token:
    conf.get_default().auth_token = token
    print("Using NGROK_AUTHTOKEN from .env")
else:
    print("No NGROK_AUTHTOKEN found in .env. Attempting to start without auth (may require free tier sign-up).")

try:
    public_url = ngrok.connect(8501).public_url
    print(f"\n" + "="*50)
    print(f"🚀 SYSTEM RUNNING SUCCESSFULLY")
    print(f"Local URL:  http://localhost:8501")
    print(f"Public URL: {public_url}")
    print("="*50 + "\n")
    
    # Keep the script running
    streamlit_process.wait()
except KeyboardInterrupt:
    print("\nShutting down...")
    streamlit_process.terminate()
except Exception as e:
    print(f"Failed to start ngrok tunnel: {e}")
    streamlit_process.terminate()
