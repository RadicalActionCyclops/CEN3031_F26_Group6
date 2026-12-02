from fastapi import HTTPException
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, joinedload

from app.features.auth.models import User, utc_now
from app.features.community.models import CommunityPost, JobListing
from app.features.community.schemas import PostCreate, PostUpdate, PostResponse, JobResponse


# Converts a database post into the response format, including its author's name.
def post_response(post: CommunityPost) -> PostResponse:
    return PostResponse(
        id=post.id,
        user_id=post.user_id,
        author_name=post.user.display_name,
        content=post.content,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )

# Retrieves all posts, newest first, along with their authors.
def get_posts(database: Session) -> list[PostResponse]:
    posts = database.scalars(
        select(CommunityPost)
        .options(joinedload(CommunityPost.user))
        .order_by(CommunityPost.created_at.desc(), CommunityPost.id.desc())
    ).all()

    return [post_response(post) for post in posts]

# Retrieves job listings using any supplied search and filter criteria.
def get_jobs(
        database: Session,
        search: str | None = None,
        employment_type: str | None = None,
        work_arrangement: str | None = None,
        field: str | None = None,
) -> list[JobResponse]:
    query = select(JobListing)

    # Search titles, company names, and descriptions without requiring exact matches.
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                JobListing.title.ilike(term),
                JobListing.company.ilike(term),
                JobListing.description.ilike(term),
            )
        )

    # Apply optional filters only when the corresponding values are provided.
    if employment_type:
        query = query.where(JobListing.employment_type == employment_type)

    if work_arrangement:
        query = query.where(JobListing.work_arrangement == work_arrangement)

    if field:
        query = query.where(JobListing.field == field)

    # Return matching listings from newest to oldest.
    jobs = database.scalars(
        query.order_by(JobListing.created_at.desc(), JobListing.id.desc())
    ).all()

    return [JobResponse.model_validate(job) for job in jobs]

# Creates a post associated with the currently authenticated user.
def create_post(
        database: Session, user: User, data: PostCreate
) -> PostResponse:
    post = CommunityPost(
        user_id=user.id,
        user=user,
        content=data.content,
    )
    database.add(post)
    database.commit()
    database.refresh(post)

    return post_response(post)

# Updates a post only if it belongs to the requesting user.
def update_post(
        database: Session, user: User, post_id: int, data: PostUpdate
) -> PostResponse:
    post = database.scalar(
        select(CommunityPost)
        .options(joinedload(CommunityPost.user))
        .where(
            CommunityPost.id == post_id,
            CommunityPost.user_id == user.id,
        )
    )

    # Return 404 for missing posts or posts owned by another user.
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")

    post.content = data.content
    post.updated_at = utc_now()

    database.commit()
    database.refresh(post)

    return post_response(post)

# Deletes a post only if it belongs to the requesting user.
def delete_post(database: Session, user: User, post_id: int) -> None:
    post = database.scalar(
        select(CommunityPost).where(
            CommunityPost.id == post_id,
            CommunityPost.user_id == user.id,
        )
    )

    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")

    database.delete(post)
    database.commit()