import base64
import logging
from email.message import EmailMessage
from typing import Any, Literal

import httpx
from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse
from starlette.routing import Route

from .config import settings

log = logging.getLogger(__name__)

mcp = FastMCP("gmail-esim-support")


def _installation_body(customer_name: str, esim_plan: str, activation_code: str) -> str:
    name = customer_name.strip() or "there"
    return (
        f"Hi {name},\n\n"
        f"Thanks for choosing our eSIM service. Your {esim_plan} is ready to install.\n\n"
        "Installation steps:\n"
        "1. Open your phone settings and go to Cellular or Mobile Data.\n"
        "2. Choose Add eSIM.\n"
        "3. Scan the QR code from your order page, or enter the activation code manually.\n"
        "4. Turn on data roaming for this eSIM after installation.\n\n"
        f"Activation code: {activation_code}\n\n"
        "If the eSIM does not activate after a few minutes, reply to this email and we will help you check it.\n\n"
        "Best regards,\n"
        "eSIM Support Team"
    )


def _support_body(customer_name: str, issue_summary: str, troubleshooting_steps: str) -> str:
    name = customer_name.strip() or "there"
    return (
        f"Hi {name},\n\n"
        "Thanks for contacting eSIM support.\n\n"
        f"Issue summary:\n{issue_summary}\n\n"
        f"Suggested next steps:\n{troubleshooting_steps}\n\n"
        "If the issue continues, please reply with a screenshot of the error message and your device model.\n\n"
        "Best regards,\n"
        "eSIM Support Team"
    )


def _build_raw_email(to_email: str, subject: str, body: str) -> str:
    message = EmailMessage()
    message["To"] = to_email
    message["From"] = settings.gmail_from_email
    message["Subject"] = subject
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")


async def _get_access_token() -> str:
    if settings.gmail_access_token:
        return settings.gmail_access_token
    if not all([settings.gmail_client_id, settings.gmail_client_secret, settings.gmail_refresh_token]):
        raise ValueError(
            "Gmail sending requires GMAIL_ACCESS_TOKEN or "
            "GMAIL_CLIENT_ID + GMAIL_CLIENT_SECRET + GMAIL_REFRESH_TOKEN"
        )

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            settings.google_oauth_token_url,
            data={
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "refresh_token": settings.gmail_refresh_token,
                "grant_type": "refresh_token",
            },
        )
        response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise ValueError("Google OAuth token response did not include access_token")
    return token


async def _send_or_draft(to_email: str, subject: str, body: str) -> dict[str, Any]:
    payload = {
        "provider": "gmail",
        "dry_run": settings.gmail_mcp_dry_run,
        "to_email": to_email,
        "from_email": settings.gmail_from_email,
        "subject": subject,
        "body": body,
    }
    if settings.gmail_mcp_dry_run:
        log.info("gmail mcp dry-run email to=%s subject=%s", to_email, subject)
        return {"status": "drafted", **payload}

    access_token = await _get_access_token()
    raw = _build_raw_email(to_email, subject, body)
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            f"{settings.gmail_api_base_url}/users/me/messages/send",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"raw": raw},
        )
        response.raise_for_status()

    data = response.json()
    log.info("gmail mcp sent email to=%s subject=%s message_id=%s", to_email, subject, data.get("id"))
    return {"status": "sent", "gmail_message_id": data.get("id"), **payload}


@mcp.tool()
async def draft_esim_installation_email(
    to_email: str,
    customer_name: str,
    esim_plan: str,
    activation_code: str,
) -> dict[str, Any]:
    """Draft an eSIM installation email for a customer using Gmail-compatible payloads."""
    subject = f"Your {esim_plan} eSIM installation guide"
    body = _installation_body(customer_name, esim_plan, activation_code)
    return {
        "status": "drafted",
        "provider": "gmail",
        "dry_run": True,
        "to_email": to_email,
        "from_email": settings.gmail_from_email,
        "subject": subject,
        "body": body,
    }


@mcp.tool()
async def send_esim_customer_email(
    to_email: str,
    customer_name: str,
    email_type: Literal["installation", "support"],
    issue_summary: str = "",
    troubleshooting_steps: str = "",
    esim_plan: str = "eSIM plan",
    activation_code: str = "",
) -> dict[str, Any]:
    """Send or dry-run a Gmail customer support email for eSIM installation or troubleshooting."""
    if email_type == "installation":
        subject = f"Your {esim_plan} eSIM installation guide"
        body = _installation_body(customer_name, esim_plan, activation_code)
    else:
        subject = "Follow-up from eSIM Support"
        body = _support_body(customer_name, issue_summary, troubleshooting_steps)
    return await _send_or_draft(to_email, subject, body)


async def health(_: Any) -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "service": "gmail-mcp-server",
            "dry_run": settings.gmail_mcp_dry_run,
        }
    )


app = mcp.streamable_http_app()
app.router.routes.append(Route("/health", health))
