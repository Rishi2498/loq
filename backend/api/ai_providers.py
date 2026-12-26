"""Settings -> AI Providers API.

Keys are write-only: they are accepted here, stored encrypted, and never
returned (only a masked hint such as ``••••abcd``). Responses and errors never
contain key material.

The configuration is installation-wide (the LLM service is a single shared
instance), so any authenticated user can change it.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.auth_deps import get_generate_user_id
from assistant.db import get_db
from services import provider_config
from services.ai_providers import ProviderError

router = APIRouter(prefix="/api/ai-providers", tags=["AI Providers"])


class ProviderUpdate(BaseModel):
    # No length limit here: a 422 response would echo the submitted value.
    # The service validates length and format with a safe message instead.
    # repr=False keeps the key out of any accidental model logging.
    api_key: Optional[str] = Field(default=None, repr=False)
    selected_model: Optional[str] = Field(default=None, max_length=100)


class ProviderTest(BaseModel):
    api_key: Optional[str] = Field(default=None, repr=False)


class DefaultRequest(BaseModel):
    provider: str = Field(max_length=32)
    model: Optional[str] = Field(default=None, max_length=100)


def _bad_request(exc: ProviderError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("")
def get_providers(
    db: Session = Depends(get_db),
    _user: str = Depends(get_generate_user_id),
):
    return provider_config.list_providers(db)


@router.put("/default")
def put_default(
    body: DefaultRequest,
    db: Session = Depends(get_db),
    _user: str = Depends(get_generate_user_id),
):
    try:
        provider_config.set_default(db, body.provider, body.model)
    except ProviderError as exc:
        raise _bad_request(exc)
    return provider_config.list_providers(db)


@router.put("/{provider}")
def put_provider(
    provider: str,
    body: ProviderUpdate,
    db: Session = Depends(get_db),
    _user: str = Depends(get_generate_user_id),
):
    try:
        provider_config.save_provider(
            db, provider, api_key=body.api_key, selected_model=body.selected_model
        )
    except ProviderError as exc:
        raise _bad_request(exc)
    return provider_config.list_providers(db)


@router.delete("/{provider}/key")
def delete_key(
    provider: str,
    db: Session = Depends(get_db),
    _user: str = Depends(get_generate_user_id),
):
    try:
        default_reset = provider_config.remove_key(db, provider)
    except ProviderError as exc:
        raise _bad_request(exc)
    result = provider_config.list_providers(db)
    result["default_reset"] = default_reset
    return result


@router.post("/{provider}/test")
def post_test(
    provider: str,
    body: ProviderTest,
    db: Session = Depends(get_db),
    _user: str = Depends(get_generate_user_id),
):
    try:
        return provider_config.check_connection(db, provider, body.api_key)
    except ProviderError as exc:  # unknown provider
        raise _bad_request(exc)
