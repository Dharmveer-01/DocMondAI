import os
import logging
from typing import List, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.document import Document
from app.schemas.workspace import (
    WorkspaceCreate, 
    WorkspaceResponse, 
    WorkspaceUpdate, 
    WorkspaceDetailResponse,
    WorkspaceMemberCreate,
    WorkspaceMemberUpdate,
    WorkspaceMemberResponse
)
from app.services.document_service import check_workspace_access, check_workspace_role
from app.vectorstore.qdrant_store import qdrant_store

logger = logging.getLogger("docmind.workspaces")

router = APIRouter()


@router.get("/", response_model=List[WorkspaceResponse])
def list_workspaces(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """List all workspaces that the current user is a member or owner of."""
    memberships = (
        db.query(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, Workspace.id == WorkspaceMember.workspace_id)
        .filter(WorkspaceMember.user_id == current_user.id)
        .order_by(Workspace.created_at.desc())
        .all()
    )

    ws_ids = [ws.id for ws, _ in memberships]
    counts_map = {}
    if ws_ids:
        rows = (
            db.query(Document.workspace_id, func.count(Document.id))
            .filter(Document.workspace_id.in_(ws_ids))
            .group_by(Document.workspace_id)
            .all()
        )
        counts_map = {wid: int(cnt) for wid, cnt in rows}

    results = []
    for ws, role in memberships:
        results.append(
            WorkspaceResponse(
                id=ws.id,
                name=ws.name,
                description=ws.description,
                owner_id=ws.owner_id,
                role=role,
                document_count=counts_map.get(ws.id, 0),
                created_at=ws.created_at,
                updated_at=ws.updated_at
            )
        )
    return results


@router.post("/", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    ws_in: WorkspaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Create a new workspace with current user as owner."""
    workspace = Workspace(
        name=ws_in.name.strip(),
        description=ws_in.description.strip(),
        owner_id=current_user.id
    )
    db.add(workspace)
    db.flush()

    # Assign owner membership
    membership = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=current_user.id,
        role="owner"
    )
    db.add(membership)
    db.commit()
    db.refresh(workspace)

    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        owner_id=workspace.owner_id,
        role="owner",
        document_count=0,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at
    )


@router.get("/{workspace_id}", response_model=WorkspaceDetailResponse)
def get_workspace_detail(
    workspace_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Fetches details of a workspace, including its members and their roles."""
    current_membership = check_workspace_access(workspace_id, current_user.id, db)

    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    doc_count = db.query(Document).filter(Document.workspace_id == ws.id).count()

    raw_members = (
        db.query(WorkspaceMember, User)
        .join(User, WorkspaceMember.user_id == User.id)
        .filter(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.joined_at.asc())
        .all()
    )

    member_items = [
        WorkspaceMemberResponse(
            id=m.id,
            workspace_id=m.workspace_id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            joined_at=m.joined_at
        )
        for m, u in raw_members
    ]

    return WorkspaceDetailResponse(
        id=ws.id,
        name=ws.name,
        description=ws.description,
        owner_id=ws.owner_id,
        role=current_membership.role,
        document_count=doc_count,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        members=member_items
    )


@router.put("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: str,
    ws_in: WorkspaceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Updates workspace name or description. Requires admin or owner role."""
    membership = check_workspace_role(workspace_id, current_user.id, db, min_role="admin")

    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    if ws_in.name is not None:
        ws.name = ws_in.name.strip()
    if ws_in.description is not None:
        ws.description = ws_in.description.strip()

    db.commit()
    db.refresh(ws)

    doc_count = db.query(Document).filter(Document.workspace_id == ws.id).count()

    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        description=ws.description,
        owner_id=ws.owner_id,
        role=membership.role,
        document_count=doc_count,
        created_at=ws.created_at,
        updated_at=ws.updated_at
    )


@router.delete("/{workspace_id}")
def delete_workspace(
    workspace_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Deletes workspace, physical documents, Qdrant vector index, and all related records.

    Strictly requires owner role.
    """
    check_workspace_role(workspace_id, current_user.id, db, min_role="owner")

    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    ws_name = ws.name

    # 1. Clean physical document files from disk
    docs = db.query(Document).filter(Document.workspace_id == workspace_id).all()
    for doc in docs:
        if os.path.exists(doc.file_path):
            try:
                os.remove(doc.file_path)
            except OSError as e:
                logger.warning("Failed to remove file '%s': %s", doc.file_path, str(e))

    # 2. Drop all workspace vectors from Qdrant
    try:
        qdrant_store.delete_workspace_vectors(workspace_id)
    except Exception as e:
        logger.warning("Failed to drop workspace vectors from Qdrant: %s", str(e))

    # 3. Cascade delete in database
    db.delete(ws)
    db.commit()

    return {
        "message": f"Workspace '{ws_name}' and all associated files and vectors were deleted.",
        "id": workspace_id
    }


# =========================================================================
# Workspace Members & RBAC Endpoints
# =========================================================================

@router.get("/{workspace_id}/members", response_model=List[WorkspaceMemberResponse])
def list_workspace_members(
    workspace_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Lists all members of the workspace. Requires active membership."""
    check_workspace_access(workspace_id, current_user.id, db)

    raw_members = (
        db.query(WorkspaceMember, User)
        .join(User, WorkspaceMember.user_id == User.id)
        .filter(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.joined_at.asc())
        .all()
    )

    return [
        WorkspaceMemberResponse(
            id=m.id,
            workspace_id=m.workspace_id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            joined_at=m.joined_at
        )
        for m, u in raw_members
    ]


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberResponse, status_code=status.HTTP_201_CREATED)
def add_workspace_member(
    workspace_id: str,
    member_in: WorkspaceMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Invites / adds an existing registered user to the workspace.

    Requires admin or owner role. Only owners can grant admin privileges.
    """
    caller_membership = check_workspace_role(workspace_id, current_user.id, db, min_role="admin")

    if member_in.role == "admin" and caller_membership.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can assign 'admin' role to members."
        )

    target_email = member_in.email.lower().strip()
    target_user = db.query(User).filter(User.email == target_email).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with email '{member_in.email}' not found. Please ask them to register first."
        )

    # Check if already a member
    existing = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == target_user.id
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"User '{member_in.email}' is already a member of this workspace (role: {existing.role})."
        )

    new_member = WorkspaceMember(
        workspace_id=workspace_id,
        user_id=target_user.id,
        role=member_in.role
    )
    db.add(new_member)
    db.commit()
    db.refresh(new_member)

    return WorkspaceMemberResponse(
        id=new_member.id,
        workspace_id=new_member.workspace_id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=new_member.role,
        joined_at=new_member.joined_at
    )


@router.put("/{workspace_id}/members/{user_id}", response_model=WorkspaceMemberResponse)
def update_workspace_member_role(
    workspace_id: str,
    user_id: str,
    role_in: WorkspaceMemberUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Updates a member's role (admin <-> member). Strictly requires workspace owner."""
    check_workspace_role(workspace_id, current_user.id, db, min_role="owner")

    target_membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id
        )
        .first()
    )
    if not target_membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found in workspace.")

    if target_membership.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot alter owner role directly. Transfer ownership or remove workspace."
        )

    target_membership.role = role_in.role
    db.commit()
    db.refresh(target_membership)

    target_user = db.query(User).filter(User.id == user_id).first()

    return WorkspaceMemberResponse(
        id=target_membership.id,
        workspace_id=target_membership.workspace_id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=target_membership.role,
        joined_at=target_membership.joined_at
    )


@router.delete("/{workspace_id}/members/{user_id}")
def remove_workspace_member(
    workspace_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
) -> Any:
    """Removes a user from workspace.

    - Owner can remove any admin or member.
    - Admin can only remove regular members.
    - Members can remove themselves (leave workspace).
    """
    caller_membership = check_workspace_access(workspace_id, current_user.id, db)

    target_membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id
        )
        .first()
    )
    if not target_membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found in workspace.")

    if target_membership.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The workspace owner cannot be removed. You can delete the workspace instead."
        )

    is_self = (current_user.id == user_id)

    if not is_self:
        # Caller is removing someone else
        if caller_membership.role == "member":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Members do not have permission to remove other users."
            )
        if caller_membership.role == "admin" and target_membership.role in {"admin", "owner"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admins cannot remove other admins or the workspace owner."
            )

    db.delete(target_membership)
    db.commit()

    return {
        "message": "User has been removed from the workspace.",
        "user_id": user_id,
        "workspace_id": workspace_id
    }
