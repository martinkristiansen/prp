from __future__ import annotations

import uuid
from sqlalchemy.orm import Session

from app.models import MemberProfile, SpaceMembership, UserAccount
from app.services.identity_service import create_membership_with_identity


def create_test_member(
    db_session: Session,
    space_id: uuid.UUID,
    role_id: uuid.UUID,
    subject_id: str | None,
    email: str | None = None,
    display_name: str | None = None,
    membership_id: uuid.UUID | None = None,
    status: str | None = None,
    identity_provider: str | None = None,
) -> SpaceMembership:
    """
    Creates a `UserAccount` + `SpaceMembership` + linked `MemberProfile` for tests.
    Never import `tests.conftest` from test modules — use this helper instead.
    """
    _acct, membership, _prof = create_membership_with_identity(
        session=db_session,
        space_id=space_id,
        role_id=role_id,
        subject_id=subject_id,
        email=email,
        identity_provider=identity_provider,
        display_name=display_name,
        membership_id=membership_id,
        status=status,
    )
    return membership


def create_test_identity_bundle(
    db_session: Session,
    space_id: uuid.UUID,
    role_id: uuid.UUID,
    subject_id: str | None,
    email: str | None = None,
    display_name: str | None = None,
    membership_id: uuid.UUID | None = None,
    status: str | None = None,
    identity_provider: str | None = None,
) -> tuple[UserAccount | None, SpaceMembership, MemberProfile]:
    return create_membership_with_identity(
        session=db_session,
        space_id=space_id,
        role_id=role_id,
        subject_id=subject_id,
        email=email,
        identity_provider=identity_provider,
        display_name=display_name,
        membership_id=membership_id,
        status=status,
    )
