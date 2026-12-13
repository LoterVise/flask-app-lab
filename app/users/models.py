from datetime import datetime
from flask_login import UserMixin
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app import db, bcrypt, login_manager


followers = db.Table(
    "followers",
    db.Column("follower_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("followed_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.CheckConstraint("follower_id != followed_id", name="no_self_follow"),
)


@login_manager.user_loader
def user_loader(user_id):
    return db.session.get(User, int(user_id))


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(db.String(64), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(db.String(120), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(db.String(128), nullable=False)

    bio: Mapped[str | None] = mapped_column(db.Text, nullable=True)
    location: Mapped[str | None] = mapped_column(db.String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(db.DateTime, default=datetime.utcnow, server_default=db.func.now())

    posts: Mapped[list["Post"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    comments: Mapped[list["Comment"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    likes: Mapped[list["PostLike"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    followed: Mapped[list["User"]] = relationship(
        secondary=followers,
        primaryjoin=(followers.c.follower_id == id),
        secondaryjoin=(followers.c.followed_id == id),
        back_populates="followers",
    )
    followers: Mapped[list["User"]] = relationship(
        secondary=followers,
        primaryjoin=(followers.c.followed_id == id),
        secondaryjoin=(followers.c.follower_id == id),
        back_populates="followed",
    )

    def check_password(self, password: str) -> bool:
        return bcrypt.check_password_hash(self.password, password)

    def is_following(self, user: "User") -> bool:
        return user in self.followed

    def follow(self, user: "User") -> None:
        if user.id != self.id and not self.is_following(user):
            self.followed.append(user)

    def unfollow(self, user: "User") -> None:
        if self.is_following(user):
            self.followed.remove(user)

    @property
    def followers_count(self) -> int:
        return len(self.followers)

    @property
    def followed_count(self) -> int:
        return len(self.followed)

    def __repr__(self) -> str:
        return f"<User('{self.email}')>"
