"""

"""
from sqlalchemy import delete, select

from app.core.database import SessionLocal, initialize_database
from app.features.auth.models import User
from app.features.profiles.models import Profile


emails = [
    "profiles.student.demo@ufl.edu",
    "profiles.alumni.demo@ufl.edu",
    "profiles.finance.demo@ufl.edu",
]

initialize_database()

with SessionLocal() as database:
    users = database.scalars(
        select(User).where(User.email.in_(emails))
    ).all()

    user_ids = [user.id for user in users]

    if user_ids:
        # Remove messages sent or received by these demo accounts.
        from app.features.messages.models import Message

        database.execute(
            delete(Message).where(
                (Message.sender_id.in_(user_ids))
                | (Message.receiver_id.in_(user_ids))
            )
        )

        # Remove their profiles.
        database.execute(
            delete(Profile).where(Profile.user_id.in_(user_ids))
        )

        # Remove the demo accounts.
        for user in users:
            database.delete(user)

        database.commit()

    print(f"Deleted {len(users)} demo accounts.")