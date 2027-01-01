"""
reporter.py
Sends scan results from the agent to the FastAPI backend.
"""

import requests
import os
import time
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("CIS_API_URL", "https://cis-audit-api.onrender.com").rstrip("/")
AUTH_TOKEN = os.getenv("CIS_AUTH_TOKEN")


def get_api_url() -> str:
    return os.getenv("CIS_API_URL", API_URL).rstrip("/")


# A free Render server sleeps when idle and can take about a minute to answer the first request.
TIMEOUT = (15, 120)


def post_with_retry(url, attempts=3, **kwargs):
    """POST again only when the server cannot have handled the request, so no scan is saved twice."""
    for attempt in range(1, attempts + 1):
        try:
            response = requests.post(url, timeout=TIMEOUT, **kwargs)
            if response.status_code not in (502, 503) or attempt == attempts:
                return response
        except requests.exceptions.ConnectTimeout:
            if attempt == attempts:
                raise
        print(f"  The server is not ready yet. Trying again ({attempt} of {attempts - 1})...")
        time.sleep(10)


def explain_error(response) -> str:
    """Turn an API error response into advice."""
    advice = {
        401: "The token has expired or is not valid. Get a new one from the Quick scan page.",
        402: "Your plan's device limit is reached. Remove a device or upgrade your plan.",
        403: "This account is not allowed to upload scans. Ask an admin of your organization.",
    }
    return advice.get(response.status_code) or f"The API returned {response.status_code}: {response.text[:300]}"


def login_for_token(email: str, password: str, remember_me: bool = True) -> str | None:
    """Log in to the dashboard API and return an access token."""
    try:
        response = post_with_retry(
            f"{get_api_url()}/auth/login",
            data={
                "username": email,
                "password": password,
                "remember_me": str(remember_me).lower(),
            },
        )
        if response.status_code == 200:
            return response.json().get("access_token")

        print(f"  API login failed {response.status_code}: {response.text}")
        return None
    except requests.exceptions.ConnectionError:
        print(f"  Cannot connect to {get_api_url()}. Check your internet connection and the API address.")
        return None
    except requests.exceptions.Timeout:
        print("  API login request timed out.")
        return None
    except Exception as e:
        print(f"  Unexpected login error: {e}")
        return None


def send_results(device: dict, results: list, token: str | None = None) -> bool:
    """
    POST scan results to the backend API.
    Returns True if successful, False if it failed.
    """
    payload = {
        "device": device,
        "results": results,
    }

    auth_token = token or AUTH_TOKEN

    if not auth_token:
        print("  No auth token provided. Log in with --email/--password or pass --token.")
        return False

    headers = {"Authorization": f"Bearer {auth_token}"}

    try:
        response = post_with_retry(
            f"{get_api_url()}/api/scans",
            json=payload,
            headers=headers,
        )
        if response.status_code == 201:
            data = response.json()
            print(f"  ✅ Scan saved — ID: {data['id']}  Score: {data['score']}%")
            return True
        else:
            print(f"  ❌ {explain_error(response)}")
            return False

    except requests.exceptions.ConnectionError:
        print(f"  ❌ Cannot connect to {get_api_url()}. Check your internet connection and the API address.")
        return False
    except requests.exceptions.Timeout:
        print("  ❌ API request timed out.")
        return False
    except Exception as e:
        print(f"  ❌ Unexpected error: {e}")
        return False
