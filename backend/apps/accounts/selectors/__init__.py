from uuid import UUID

from apps.accounts.models import User


def get_user_by_id(user_id: UUID) -> User | None:
    """Return a user instance by UUID if it exists."""
    return User.objects.filter(id=user_id).first()
