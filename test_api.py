#!/usr/bin/env python
"""Test API endpoints to diagnose issues."""
import httpx
import time
import sys

# Wait a moment for the server to be ready
time.sleep(2)

try:
    print("Testing /health endpoint...")
    r = httpx.get("http://localhost:8000/health", timeout=5)
    print(f"Status: {r.status_code}")
    print(f"Response: {r.text}")
    print()
    
    print("Testing / (frontend) endpoint...")
    r = httpx.get("http://localhost:8000/", timeout=5)
    print(f"Status: {r.status_code}")
    if r.status_code == 200:
        print(f"Response length: {len(r.text)} bytes")
        print(f"First 200 chars: {r.text[:200]}")
    else:
        print(f"Response: {r.text}")
    
except Exception as e:
    print(f"Error: {e}", file=sys.stderr)
    sys.exit(1)
