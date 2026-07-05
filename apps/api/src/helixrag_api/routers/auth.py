from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from helixrag_api.deps import CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import LoginIn, TokenOut, UserOut
from helixrag_core.config import Settings
from helixrag_core.errors import InvalidTokenError
from helixrag_core.services import auth_service
from helixrag_core.services.auth_service import normalize_email

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "helixrag_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_ttl_days * 86400,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login")
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> TokenOut:
    limiter = request.app.state.login_limiter
    email = normalize_email(body.email)
    limiter.check(f"login:ip:{_client_ip(request)}")
    limiter.check(f"login:email:{email}")
    pair = await auth_service.login(session, settings, email=email, password=body.password)
    _set_refresh_cookie(response, pair.refresh_token, settings)
    return TokenOut(access_token=pair.access_token, user=UserOut.model_validate(pair.user))


@router.post("/refresh")
async def refresh(
    request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> TokenOut:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise InvalidTokenError()
    request.app.state.refresh_limiter.check(f"refresh:ip:{_client_ip(request)}")
    pair = await auth_service.refresh(session, settings, refresh_token=token)
    _set_refresh_cookie(response, pair.refresh_token, settings)
    return TokenOut(access_token=pair.access_token, user=UserOut.model_validate(pair.user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, session: SessionDep) -> None:
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        await auth_service.logout(session, refresh_token=token)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


@router.get("/me")
async def me(user: CurrentUserDep) -> UserOut:
    return UserOut.model_validate(user)
