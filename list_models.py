"""
list_models.py -- Tumhari Gemini key par kaun se models chalte hain, ye dikhata hai.
Chalane ka tareeqa:  python list_models.py
Key screen par nahi dikhayi jaati.
"""

import os

from dotenv import load_dotenv
from google import genai

load_dotenv()
key = os.getenv("GEMINI_API_KEY")
if not key:
    raise SystemExit("GEMINI_API_KEY .env mein nahi mili")

client = genai.Client(api_key=key)
names = []
for m in client.models.list():
    actions = getattr(m, "supported_actions", None) or []
    if "generateContent" in actions:
        names.append(m.name.replace("models/", ""))

print(f"{len(names)} models mile jo chat kar sakte hain:\n")
for n in sorted(names):
    print(" ", n)
