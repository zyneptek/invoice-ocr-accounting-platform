from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import hash_password, verify_password, create_access_token, decode_token
from app.models.user import User
from app.schemas.user import UserCreate, UserLogin, UserOut, TokenOut, ForgotPasswordRequest, ResetPasswordRequest, ProfileUpdate
from app.services.email import send_email

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=400, detail="Bu e-posta zaten kayıtlı")

    if body.role == "freelancer":
        if not body.invoice_name or not body.invoice_name.strip():
            raise HTTPException(status_code=422, detail="Freelancer hesabı için faturadaki isim zorunludur")
        if not body.tax_number or not body.tax_number.strip():
            raise HTTPException(status_code=422, detail="Freelancer hesabı için vergi/TC kimlik numarası zorunludur")

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        role=body.role,
        full_name=body.full_name,
        phone=body.phone,
        invoice_name=body.invoice_name,
        tax_number=body.tax_number,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(str(user.id))
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="E-posta veya şifre hatalı")

    token = create_access_token(str(user.id))
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.put("/profile", response_model=UserOut)
def update_profile(
    body: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.post("/forgot-password", status_code=200)
def forgot_password(body: ForgotPasswordRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    # TODO: production'da unique reset token DB'ye kaydedilmeli, access token kullanılmamalı
    user = db.query(User).filter(User.email == body.email).first()
    if user:
        reset_token = create_access_token(str(user.id))
        reset_link = f"http://localhost:5173/reset-password?token={reset_token}"
        background_tasks.add_task(
            send_email,
            to=user.email,
            subject="Artı — Şifre Sıfırlama",
            body=f"Şifrenizi sıfırlamak için linke tıklayın:\n{reset_link}\n\nLink 7 gün geçerlidir.",
        )
    # Güvenlik: kullanıcı bulunamasa bile aynı mesajı ver
    return {"message": "Eğer bu e-posta kayıtlıysa, sıfırlama linki gönderildi"}


@router.post("/reset-password", status_code=200)
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)):
    user_id = decode_token(body.token)
    if not user_id:
        raise HTTPException(status_code=400, detail="Geçersiz veya süresi dolmuş link")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"message": "Şifreniz başarıyla güncellendi"}
