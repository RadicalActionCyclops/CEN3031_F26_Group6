from fastapi import HTTPException
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, joinedload

from app.features.auth.models import User, utc_now
from app.features.community.models import AlumniPost, CommunityPost, JobListing
from app.features.community.schemas import (
    PostCreate,
    PostUpdate,
    PostResponse,
    JobResponse,
)

# Allows the post functions to work with either board's model.
PostModel = type[CommunityPost] | type[AlumniPost]


# Converts a database post into the response format, including its author's name.
def post_response(post: CommunityPost | AlumniPost) -> PostResponse:
    return PostResponse(
        id=post.id,
        user_id=post.user_id,
        author_name=post.user.display_name,
        content=post.content,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


# Retrieves posts from the selected board, newest first, along with their authors.
def get_posts(
    database: Session, model: PostModel = CommunityPost
) -> list[PostResponse]:
    posts = database.scalars(
        select(model)
        .options(joinedload(model.user))
        .order_by(model.created_at.desc(), model.id.desc())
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


# Creates a post on the selected board for the currently authenticated user.
def create_post(
    database: Session,
    user: User,
    data: PostCreate,
    model: PostModel = CommunityPost,
) -> PostResponse:
    post = model(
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
    database: Session,
    user: User,
    post_id: int,
    data: PostUpdate,
    model: PostModel = CommunityPost,
) -> PostResponse:
    post = database.scalar(
        select(model)
        .options(joinedload(model.user))
        .where(
            model.id == post_id,
            model.user_id == user.id,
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
def delete_post(
    database: Session,
    user: User,
    post_id: int,
    model: PostModel = CommunityPost,
) -> None:
    post = database.scalar(
        select(model).where(
            model.id == post_id,
            model.user_id == user.id,
        )
    )

    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")

    database.delete(post)
    database.commit()