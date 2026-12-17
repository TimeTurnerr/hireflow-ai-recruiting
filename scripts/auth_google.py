from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from hireflow.app.config import settings

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.send",
]


def main():
    flow = InstalledAppFlow.from_client_secrets_file(settings.google_credentials_path, SCOPES)
    creds = flow.run_local_server(port=0)
    Path(settings.google_token_path).write_text(creds.to_json())
    print(f"Saved OAuth token to {settings.google_token_path}")


if __name__ == "__main__":
    main()
