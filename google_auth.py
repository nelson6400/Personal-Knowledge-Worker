import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

EXERCISE_DIR = Path(__file__).parent
CREDENTIALS_PATH = EXERCISE_DIR / "credentials" / "google_credentials.json"
TOKEN_PATH = EXERCISE_DIR / "tokens" / "token.json"


def authenticate_google():
    """
    Authenticate with Google Drive API using OAuth2.
    On first run, opens a browser for the user to grant permission.
    On subsequent runs, uses the cached token (refreshes if expired).
    Returns a google.oauth2.credentials.Credentials object.
    """
    # Ensure directories exist
    TOKEN_PATH.parent.mkdir(exist_ok=True)

    if not CREDENTIALS_PATH.exists():
        print(f"ERROR: google_credentials.json not found!")
        print(f"Please place your credentials file at: {CREDENTIALS_PATH}")
        print("See setup instructions for how to create it in Google Cloud Console.")
        return None

    creds = None

    # Load existing token if available
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    # If no valid credentials, authenticate
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print("Refreshing expired credentials...")
            creds.refresh(Request())
        else:
            print("Opening browser for authentication...")
            print("Please log in and grant permissions.")
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
            creds = flow.run_local_server(port=0)

        # Save credentials for next time
        with open(TOKEN_PATH, "w") as token:
            token.write(creds.to_json())
        print("Credentials saved!")

    print("Authentication successful!")
    return creds


if __name__ == "__main__":
    creds = authenticate_google()
    if creds:
        print("Ready to access Google Drive!")
