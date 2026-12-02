from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_csrf, require_verified_member, require_verified_alumni
from app.features.auth.models import User
from app.features.community.schemas import (
    PostCreate,
    PostUpdate,
    PostResponse,
    JobResponse,
)
from app.features.community.models import AlumniPost
from app.features.community.service import (
    get_posts,
    get_jobs,
    create_post,
    update_post,
    delete_post,
)

# Groups the community post endpoints under a shared URL prefix.
# All endpoints require an authenticated, verified community member.
community_router = APIRouter(
    prefix="/api/community/posts",
    tags=["community"],
    dependencies=[Depends(require_verified_member)]
)

# Reusable dependencies for database sessions and authenticated members.
Database = Annotated[Session, Depends(get_db)]
Member = Annotated[User, Depends(require_verified_member)]
Alumni = Annotated[User, Depends(require_verified_alumni)]

# --- Alumni-Only Board Routes ---
# Returns all posts on the alumni board.
@community_router.get("/alumni", response_model=list[PostResponse])
def list_alumni_posts(database: Database, _user: Alumni):
    return get_posts(database, model=AlumniPost)


@community_router.post(
    "/alumni",
    response_model=PostResponse,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def publish_alumni_post(data: PostCreate, database: Database, user: Alumni):
    return create_post(database, user, data, model=AlumniPost)


@community_router.patch(
    "/alumni/{post_id}",
    response_model=PostResponse,
    dependencies=[Depends(require_csrf)],
)
def edit_alumni_post(post_id: int, data: PostUpdate, database: Database, user: Alumni):
    return update_post(database, user, post_id, data, model=AlumniPost)


@community_router.delete(
    "/alumni/{post_id}",
    status_code=204,
    dependencies=[Depends(require_csrf)],
)
def remove_alumni_post(post_id: int, database: Database, user: Alumni):
    delete_post(database, user, post_id, model=AlumniPost)


# --- General Community Board Routes ---
# Returns all community posts.
@community_router.get("", response_model=list[PostResponse])
def list_posts(database: Database):
    return get_posts(database)

# Publishes a new post. CSRF protection prevents unauthorized cross-site submissions.
@community_router.post(
    "",
    response_model=PostResponse,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def publish_post(data: PostCreate, database: Database, user: Member):
    return create_post(database, user, data)

# Updates an existing post belonging to the authenticated user.
@community_router.patch(
    "/{post_id}",
    response_model=PostResponse,
    dependencies=[Depends(require_csrf)],
)
def edit_post(post_id: int, data: PostUpdate, database: Database, user: Member):
    return update_post(database, user, post_id, data)

# Deletes an existing post belonging to the authenticated user.
@community_router.delete(
    "/{post_id}",
    status_code=204,
    dependencies=[Depends(require_csrf)],
)
def remove_post(post_id: int, database: Database, user: Member):
    delete_post(database, user, post_id)


# Provides read-only access to job and internship listings.
jobs_router = APIRouter(
    prefix="/api/community/jobs",
    tags=["community"],
    dependencies=[Depends(require_verified_member)],
)


# Returns job listings, optionally filtered by search terms and listing attributes.
@jobs_router.get("", response_model=list[JobResponse])
def list_jobs(
    database: Database,
    search: str | None = Query(default=None),
    employment_type: str | None = Query(default=None),
    work_arrangement: str | None = Query(default=None),
    field: str | None = Query(default=None),
):
    return get_jobs(
        database,
        search,
        employment_type,
        work_arrangement,
        field
    )