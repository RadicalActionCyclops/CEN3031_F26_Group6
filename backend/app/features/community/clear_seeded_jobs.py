"""Delete the sample job listings created by seed_jobs."""

from sqlalchemy import delete, select

from app.core.database import SessionLocal
from app.features.community.models import JobListing


def clear_seed_jobs() -> None:
    # Match the sample listings by their identifying demo description.
    with SessionLocal() as database:
        result = database.execute(
            delete(JobListing).where(
                # Only delete demo listings; preserve other job records.
                JobListing.description.like("DEMO LISTING%")
            )
        )
        database.commit()

    print(f"Deleted {result.rowcount} seeded job listing(s).")


if __name__ == "__main__":
    clear_seed_jobs()