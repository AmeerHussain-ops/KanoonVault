"""
OpenRouter API key check.

Asks OpenRouter about the key itself. No AI model is used, so the check costs
nothing and doesn't break when a model is withdrawn.
"""
import httpx


class APIKeyTestResult:
    """Result of an API key test. `message` is safe to show; it never holds the key."""

    def __init__(self, valid: bool, status: str, message: str, details: dict = None):
        self.valid = valid
        self.status = status
        self.message = message
        self.details = details or {}


def _key_url() -> str:
    from config import OPENROUTER_URL
    return OPENROUTER_URL.replace("/chat/completions", "/key")


async def test_api_key_async(api_key: str, timeout: int = 10) -> APIKeyTestResult:
    """Check a key with OpenRouter. The key is sent in a header, not the URL."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(_key_url(), headers={"Authorization": f"Bearer {api_key}"})
    except httpx.TimeoutException:
        return APIKeyTestResult(False, "timeout", "⏱️ OpenRouter took too long to reply. Try again in a moment.")
    except httpx.HTTPError as e:
        print(f"[Setup] Key test could not connect: {type(e).__name__}")
        return APIKeyTestResult(False, "no_internet", "🌐 Could not reach OpenRouter. Check your internet connection.")

    code = response.status_code
    details = {"status_code": code}
    if code == 200:
        return APIKeyTestResult(True, "valid", "✅ Your API key works.", details)
    if code in (401, 403):
        return APIKeyTestResult(
            False, "invalid_key",
            "❌ OpenRouter rejected this key. Check that you copied all of it.", details)
    if code == 429:
        return APIKeyTestResult(
            False, "rate_limited", "⚠️ Too many requests. Wait a minute, then test again.", details)
    if code >= 500:
        return APIKeyTestResult(
            False, "provider_unavailable", "⚠️ OpenRouter has a problem right now. Try again later.", details)
    return APIKeyTestResult(False, "api_error", f"❌ OpenRouter returned an unexpected reply (code {code}).", details)
