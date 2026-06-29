"""
Minimal Gmail MCP Server.
Exposes a POST /send endpoint that the Notification Agent calls.
Uses Gmail API via OAuth2 service account credentials.
"""

import base64
import json
import os
from email.mime.text import MIMEText

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Gmail MCP Server", version="1.0.0")


class SendRequest(BaseModel):
    to: str
    subject: str
    body: str


def _get_gmail_service():
    """Build Gmail API service from OAuth credentials."""
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build

        creds_path = os.getenv("GMAIL_MCP_CREDENTIALS", "./gmail_credentials.json")

        if not os.path.exists(creds_path):
            raise FileNotFoundError(f"Gmail credentials not found at {creds_path}")

        with open(creds_path) as f:
            creds_data = json.load(f)

        creds = Credentials(
            token=creds_data.get("token"),
            refresh_token=creds_data.get("refresh_token"),
            token_uri="https://oauth2.googleapis.com/token",
            client_id=creds_data.get("client_id"),
            client_secret=creds_data.get("client_secret"),
            scopes=["https://www.googleapis.com/auth/gmail.send"],
        )

        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            # Persist refreshed token
            creds_data["token"] = creds.token
            with open(creds_path, "w") as f:
                json.dump(creds_data, f)

        return build("gmail", "v1", credentials=creds)

    except Exception as e:
        raise RuntimeError(f"Failed to initialise Gmail service: {e}")


@app.post("/send")
async def send_email(request: SendRequest):
    try:
        service = _get_gmail_service()

        message = MIMEText(request.body, "plain")
        message["to"] = request.to
        message["subject"] = request.subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        service.users().messages().send(
            userId="me",
            body={"raw": raw},
        ).execute()

        return {"status": "sent", "to": request.to}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8502)
