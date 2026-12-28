"""
Make an account a platform admin. Nobody can do this through the API.

    python make_admin.py you@example.com
"""
import sys

from sqlmodel import Session, func, select

from database import engine
from models.user import User, UserRole


def make_admin(session: Session, email: str) -> bool:
    user = session.exec(select(User).where(func.lower(User.email) == email.strip().lower())).first()
    if user:
        user.role = UserRole.PLATFORM_ADMIN
        session.add(user)
        session.commit()
    return user is not None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with Session(engine) as db:
        if not make_admin(db, sys.argv[1]):
            sys.exit("There is no account with that email address. Sign up first.")
    print("Done. Sign in again to see the platform pages.")
