"""Transaction-scoped PostgreSQL RLS identity context helper.

Sets ``app.current_user_id`` and ``app.current_user_role`` via ``SET LOCAL``
inside the active PostgreSQL transaction so Row Level Security policies know
the authenticated FastAPI JWT user without trusting any frontend-supplied ID.
"""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_rls_context(db: Session, user_id: uuid.UUID | str, role: str) -> None:
    """Bind authenticated user identity strictly for the current DB transaction."""
    if db.get_bind().dialect.name != "postgresql":
        return
    clean_uid = str(uuid.UUID(str(user_id)))
    clean_role = role.strip().lower()
    if clean_role not in ("teacher", "student"):
        raise ValueError(f"Unsupported RLS role '{role}'.")
    db.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": clean_uid},
    )
    db.execute(
        text("SELECT set_config('app.current_user_role', :role, true)"),
        {"role": clean_role},
    )
