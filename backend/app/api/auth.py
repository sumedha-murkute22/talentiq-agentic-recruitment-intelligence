"""Authentication, organisations, memberships, and RBAC endpoints."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_permission
from app.core.logging import record_audit_log
from app.core.security import (
    ALL_ROLES,
    ROLE_LABELS,
    ROLE_ORG_ADMIN,
    ROLE_PERMISSIONS,
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.models import Membership, Organisation, User
from app.db.session import get_db
from app.schemas.api import (
    CreateOrgRequest,
    InviteMemberRequest,
    LoginRequest,
    RegisterRequest,
    SwitchOrgRequest,
    TokenResponse,
    UserSummary,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Organisations"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "org"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def _build_token_response(db: Session, user: User, org: Organisation, role: str) -> TokenResponse:
    token, _, expire = create_access_token(user.id, org.id, role)
    memberships = (
        db.query(Membership, Organisation)
        .join(Organisation, Membership.org_id == Organisation.id)
        .filter(Membership.user_id == user.id)
        .all()
    )
    orgs = [
        {"id": o.id, "name": o.name, "industry": o.industry, "role": m.role, "role_label": ROLE_LABELS.get(m.role, m.role)}
        for m, o in memberships
    ]
    return TokenResponse(
        access_token=token,
        expires_at=expire,
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=role,
            role_label=ROLE_LABELS.get(role, role),
            org_id=org.id,
            org_name=org.name,
            permissions=ROLE_PERMISSIONS.get(role, []),
        ),
        organisations=orgs,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    org = Organisation(name=payload.organisation_name.strip(), slug=_slugify(payload.organisation_name), industry=payload.industry)
    db.add(org)
    db.flush()

    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()

    membership = Membership(user_id=user.id, org_id=org.id, role=ROLE_ORG_ADMIN, is_default=True)
    db.add(membership)
    db.commit()

    record_audit_log(
        db, org.id, "user.register", "user", user.id, user_id=user.id,
        details={"email": email, "organisation": org.name},
        ip_address=request.client.host if request.client else None,
    )
    return _build_token_response(db, user, org, ROLE_ORG_ADMIN)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    q = db.query(Membership, Organisation).join(Organisation, Membership.org_id == Organisation.id).filter(Membership.user_id == user.id)
    if payload.org_id:
        pair = q.filter(Membership.org_id == payload.org_id).first()
    else:
        pair = q.order_by(Membership.is_default.desc()).first()
    if not pair:
        raise HTTPException(status_code=403, detail="User does not belong to any accessible organisation.")

    membership, org = pair
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    record_audit_log(
        db, org.id, "user.login", "user", user.id, user_id=user.id,
        details={"role": membership.role},
        ip_address=request.client.host if request.client else None,
    )
    return _build_token_response(db, user, org, membership.role)


@router.post("/logout")
def logout(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    record_audit_log(db, ctx.org_id, "user.logout", "user", ctx.user.id, user_id=ctx.user.id)
    return {"status": "logged_out", "message": "Session closed successfully."}


@router.get("/me")
def get_me(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    memberships = (
        db.query(Membership, Organisation)
        .join(Organisation, Membership.org_id == Organisation.id)
        .filter(Membership.user_id == ctx.user.id)
        .all()
    )
    return {
        "user": UserSummary(
            id=ctx.user.id,
            email=ctx.user.email,
            full_name=ctx.user.full_name,
            role=ctx.role,
            role_label=ctx.role_label,
            org_id=ctx.org_id,
            org_name=ctx.org.name,
            permissions=ctx.permissions,
        ),
        "organisations": [
            {"id": o.id, "name": o.name, "industry": o.industry, "role": m.role, "role_label": ROLE_LABELS.get(m.role, m.role)}
            for m, o in memberships
        ],
    }


@router.post("/organisations", response_model=TokenResponse, status_code=201)
def create_organisation(payload: CreateOrgRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    org = Organisation(name=payload.name.strip(), slug=_slugify(payload.name), industry=payload.industry)
    db.add(org)
    db.flush()
    db.add(Membership(user_id=ctx.user.id, org_id=org.id, role=ROLE_ORG_ADMIN, is_default=False))
    db.commit()
    record_audit_log(db, org.id, "org.create", "organisation", org.id, user_id=ctx.user.id, details={"name": org.name})
    return _build_token_response(db, ctx.user, org, ROLE_ORG_ADMIN)


@router.post("/switch-org", response_model=TokenResponse)
def switch_organisation(payload: SwitchOrgRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    pair = (
        db.query(Membership, Organisation)
        .join(Organisation, Membership.org_id == Organisation.id)
        .filter(Membership.user_id == ctx.user.id, Membership.org_id == payload.org_id)
        .first()
    )
    if not pair:
        raise HTTPException(status_code=403, detail="Access denied to requested organisation.")
    membership, org = pair
    return _build_token_response(db, ctx.user, org, membership.role)


@router.get("/members")
def list_members(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = (
        db.query(Membership, User)
        .join(User, Membership.user_id == User.id)
        .filter(Membership.org_id == ctx.org_id)
        .all()
    )
    return {
        "members": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": m.role,
                "role_label": ROLE_LABELS.get(m.role, m.role),
                "joined_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m, u in rows
        ],
        "available_roles": [{"code": r, "label": ROLE_LABELS[r]} for r in ALL_ROLES],
    }


@router.post("/members", status_code=201)
def add_member(payload: InviteMemberRequest, ctx: AuthContext = Depends(require_permission("users:manage")), db: Session = Depends(get_db)):
    if payload.role not in ALL_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Choose from: {ALL_ROLES}")
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
        db.add(user)
        db.flush()
    existing = db.query(Membership).filter(Membership.user_id == user.id, Membership.org_id == ctx.org_id).first()
    if existing:
        existing.role = payload.role
    else:
        db.add(Membership(user_id=user.id, org_id=ctx.org_id, role=payload.role, is_default=False))
    db.commit()
    record_audit_log(db, ctx.org_id, "member.add", "user", user.id, user_id=ctx.user.id, details={"email": email, "role": payload.role})
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": payload.role, "role_label": ROLE_LABELS[payload.role]}
