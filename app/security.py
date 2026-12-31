import hmac

from fastapi import Header, HTTPException, Request


async def require_api_key(
    request: Request, x_api_key: str | None = Header(default=None)
) -> None:
    expected: str = request.app.state.api_key
    if request.app.state.production and len(expected) < 16:
        raise HTTPException(status_code=503, detail="Service unavailable")
    if expected and not hmac.compare_digest(expected.encode(), (x_api_key or "").encode()):
        raise HTTPException(status_code=401, detail="Unauthorized")
