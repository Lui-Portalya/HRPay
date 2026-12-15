from fastapi import Response

from app.core.config import Settings

ACCESS_COOKIE = "hrpay_access"
REFRESH_COOKIE = "hrpay_refresh"
CSRF_COOKIE = "hrpay_csrf"
CSRF_HEADER = "X-CSRF-Token"
PLATFORM_COOKIE = "hrpay_platform"
REFRESH_PATH = "/api/auth"


def set_session_cookies(
    response: Response, settings: Settings, *, access: str, refresh: str, csrf: str
) -> None:
    secure = settings.cookie_secure
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        max_age=settings.access_token_minutes * 60,
        httponly=True,
        path="/",
        secure=secure,
        samesite="lax",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        path=REFRESH_PATH,
        secure=secure,
        samesite="lax",
    )
    # Readable by JS on purpose (double-submit CSRF token).
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=settings.refresh_token_days * 86400,
        httponly=False,
        path="/",
        secure=secure,
        samesite="lax",
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH)
    response.delete_cookie(CSRF_COOKIE, path="/")


def set_platform_cookies(response: Response, settings: Settings, *, token: str, csrf: str) -> None:
    ttl = settings.platform_session_minutes * 60
    response.set_cookie(
        PLATFORM_COOKIE,
        token,
        max_age=ttl,
        httponly=True,
        path="/api/platform",
        secure=settings.cookie_secure,
        samesite="strict",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=ttl,
        httponly=False,
        path="/",
        secure=settings.cookie_secure,
        samesite="lax",
    )


def clear_platform_cookies(response: Response) -> None:
    response.delete_cookie(PLATFORM_COOKIE, path="/api/platform")
