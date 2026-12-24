"""Personal keys, for using Twiggy from Claude, Cursor and other AI apps."""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.visitor import CurrentUserId, check_origin
from app.db.session import transaction
from app.services import tokens
from app.services.tokens import KeyList, NewKey

router = APIRouter(prefix="/api/keys", dependencies=[Depends(check_origin)])


@router.get("")
def show_keys(user_id: CurrentUserId) -> KeyList:
    with transaction() as db:
        return tokens.list_keys(db, user_id)


@router.post("", status_code=201)
def make_key(user_id: CurrentUserId) -> NewKey:
    """The only answer that holds the key itself."""
    with transaction() as db:
        return tokens.create_key(db, user_id)


@router.post("/{key_id}/cancel")
def cancel_key(key_id: UUID, user_id: CurrentUserId) -> KeyList:
    with transaction() as db:
        return tokens.cancel_key(db, user_id, key_id)
