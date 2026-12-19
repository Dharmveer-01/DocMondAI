from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_active_user
from app.core.security import get_password_hash, verify_password, create_access_token
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.auth import UserCreate, UserLogin, UserResponse, Token, WorkspaceSummary

router = APIRouter()


def _build_user_response(user: User, db: Session) -> UserResponse:
    """Helper to populate workspace memberships into UserResponse."""
    memberships = (
        db.query(WorkspaceMember, Workspace)
        .join(Workspace, WorkspaceMember.workspace_id == Workspace.id)
        .filter(WorkspaceMember.user_id == user.id)
        .all()
    )
    workspaces = [
        WorkspaceSummary(id=ws.id, name=ws.name, role=mem.role)
        for mem, ws in memberships
    ]
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        created_at=user.created_at,
        workspaces=workspaces
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: Session = Depends(get_db)) -> Any:
    """Register a new user and initialize their primary workspace."""
    # Check if email is already taken
    existing_user = db.query(User).filter(User.email == user_in.email.lower().strip()).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email address already exists."
        )

    # Create new user
    user = User(
        email=user_in.email.lower().strip(),
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name.strip()
    )
    db.add(user)
    db.flush()  # Flush to get user.id

    # Automatically provision a default workspace
    default_workspace = Workspace(
        name="Personal Knowledge Base",
        description=f"Default private workspace for {user.full_name}",
        owner_id=user.id
    )
    db.add(default_workspace)
    db.flush()

    # Add user as owner of the default workspace
    membership = WorkspaceMember(
        workspace_id=default_workspace.id,
        user_id=user.id,
        role="owner"
    )
    db.add(membership)
    db.commit()
    db.refresh(user)

    return _build_user_response(user, db)


@router.post("/login", response_model=Token)
def login(login_data: UserLogin, db: Session = Depends(get_db)) -> Any:
    """Authenticate user with email and password and return a JWT access token."""
    user = db.query(User).filter(User.email == login_data.email.lower().strip()).first()
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user account."
        )

    access_token = create_access_token(subject=user.id)
    user_resp = _build_user_response(user, db)

    return Token(
        access_token=access_token,
        token_type="bearer",
        user=user_resp
    )


@router.post("/login/form", response_model=Token, include_in_schema=False)
def login_form(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> Any:
    """OAuth2 compatible token endpoint for OpenAPI / Swagger UI test integration."""
    return login(UserLogin(email=form_data.username, password=form_data.password), db=db)


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> Any:
    """Fetch current authenticated user profile and their associated workspaces."""
    return _build_user_response(current_user, db)
