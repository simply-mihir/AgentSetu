"""
Turn off two-step sign-in for someone who lost both their phone and their recovery codes.
Make sure that it is really them first. Nobody can do this through the API.

    python reset_two_step.py someone@example.com
"""
import sys

from sqlmodel import Session, func, select

from database import engine
from models.user import User
from services import two_step


def reset(session: Session, email: str) -> bool:
    user = session.exec(select(User).where(func.lower(User.email) == email.strip().lower())).first()
    if user:
        two_step.remove(session, user)
        session.commit()
    return user is not None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with Session(engine) as db:
        if not reset(db, sys.argv[1]):
            sys.exit("There is no account with that email address.")
    print("Done. Their password alone is enough to sign in now.")
