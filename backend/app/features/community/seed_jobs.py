"""Populate the community jobs board with sample listings for local development."""
from sqlalchemy import select

from app.core.database import SessionLocal, initialize_database
from app.features.community.models import JobListing


# Sample listings used to demonstrate jobs board search and filtering.
jobs = [
    {
        "title": "Super Hacker Intern",
        "company": "Sample Technology Company",
        "description": "DEMO LISTING: Internship involving hacking into people's stuff.",
        "employment_type": "internship",
        "work_arrangement": "hybrid",
        "field": "technology",
        "location": "Gainesville, FL",
        "application_url": "https://hackertyper.net",
    },
    {
        "title": "Junior Web Developer",
        "company": "Sample Web Solutions",
        "description": "DEMO LISTING: DEVELOPERS, DEVELOPERS, DEVELOPERS, DEVELOPERS",
        "employment_type": "full-time",
        "work_arrangement": "remote",
        "field": "technology",
        "location": "Remote",
        "application_url": "https://www.youtube.com/watch?v=KMU0tzLwhbE",
    },
    {
        "title": "Legal Assistant",
        "company": "Giles, Giles & Fripp Partners, LLC",
        "description": "DEMO LISTING: Hey Joe! Go get me some coffee.",
        "employment_type": "part-time",
        "work_arrangement": "on-site",
        "field": "law",
        "location": "Cooper City, FL",
        "application_url": "https://www.youtube.com/watch?v=_T24lHnB7N8",
    },
    {
        "title": "Unpaid Intern",
        "company": "Organization Without a Cool Acronym",
        "description": "DEMO LISTING: Internship assisting with camera operation and other agency tasks.",
        "employment_type": "internship",
        "work_arrangement": "on-site",
        "field": "espionage",
        "location": "Danville",
        "application_url": "https://www.youtube.com/watch?v=CSdJ4YtsO4Y",
    },
]


if __name__ == "__main__":
    # Ensure the database and required tables exist before inserting listings.
    initialize_database()

    with SessionLocal() as database:
        # Avoid inserting duplicate sample listings when the script is run again.
        if database.scalar(select(JobListing.id).limit(1)) is None:
            database.add_all([JobListing(**job) for job in jobs])
            database.commit()
            print("Sample job listings added.")
        else:
            print("Job listings already exist; skipping seed.")