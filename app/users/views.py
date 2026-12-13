from flask import Blueprint, render_template, request, url_for, redirect, flash, abort
from flask_login import login_user, login_required, current_user, logout_user
from sqlalchemy.orm import selectinload
from app import db, bcrypt
from app.email import send_notification_email
from app.posts.models import Post
from .models import User
from .forms import RegistrationForm, LoginForm, EditProfileForm

users_bp = Blueprint('users', __name__, template_folder='templates')


@users_bp.route("/hi/<string:name>")
def greetings(name):
    name = name.upper()
    age = request.args.get("age", None, type=int)
    return render_template("users/hi.html", name=name, age=age)


@users_bp.route("/admin")
def admin():
    to_url = url_for("users.greetings", name="administrator", age=45, _external=True)
    return redirect(to_url)


@users_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('users.account'))

    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.scalars(db.select(User).where(User.email == form.email.data)).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            flash('You logged in successfully!', 'success')
            return redirect(url_for('users.account'))
        else:
            flash('Невірний email або пароль. Спробуйте ще раз.', 'danger')

    return render_template('users/login.html', form=form, title='Login')


@users_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('users.account'))

    form = RegistrationForm()
    if form.validate_on_submit():
        hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        user = User(
            username=form.username.data,
            email=form.email.data,
            password=hashed_password
        )
        db.session.add(user)
        db.session.commit()
        flash(f'Account created for {form.username.data}!', 'success')
        return redirect(url_for('users.login'))
    return render_template('users/register.html', form=form, title='Register')


@users_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    logout_user()
    flash('You have successfully logged out.', 'info')
    return redirect(url_for('users.login'))


@users_bp.route('/account')
@login_required
def account():
    return render_template('users/account.html', user=current_user)


@users_bp.route('/account/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    form = EditProfileForm(
        original_username=current_user.username,
        original_email=current_user.email,
        obj=current_user
    )
    if form.validate_on_submit():
        current_user.username = form.username.data
        current_user.email = form.email.data
        current_user.location = form.location.data
        current_user.bio = form.bio.data
        db.session.commit()
        flash('Профіль успішно оновлено!', 'success')
        return redirect(url_for('users.account'))

    return render_template('users/edit_profile.html', form=form)


@users_bp.route('/list')
@login_required
def users_list():
    users = db.session.scalars(
        db.select(User).options(selectinload(User.followers), selectinload(User.followed)).order_by(User.id)
    ).all()
    return render_template('users/users_list.html', users=users)


@users_bp.route('/<string:username>')
def user_profile(username):
    user = db.session.scalar(
        db.select(User)
        .options(selectinload(User.followers), selectinload(User.followed))
        .where(User.username == username)
    )
    if not user:
        abort(404)

    posts_stmt = db.select(Post).where(Post.user_id == user.id).order_by(Post.posted.desc())
    if not (current_user.is_authenticated and current_user.id == user.id):
        posts_stmt = posts_stmt.where(Post.is_active.is_(True))
    posts = db.session.scalars(posts_stmt).all()

    return render_template('users/user_profile.html', user=user, posts=posts)


@users_bp.route('/<string:username>/follow', methods=['POST'])
@login_required
def follow(username):
    user = db.session.scalar(db.select(User).where(User.username == username))
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash('Ви не можете підписатися на самого себе.', 'warning')
        return redirect(request.referrer or url_for('users.user_profile', username=username))

    if not current_user.is_following(user):
        current_user.follow(user)
        db.session.commit()
        send_notification_email(
            to=user.email,
            subject='Новий підписник',
            body=f'Користувач {current_user.username} підписався на ваш профіль!'
        )
    flash(f'Ви підписалися на {user.username}!', 'success')
    return redirect(request.referrer or url_for('users.user_profile', username=username))


@users_bp.route('/<string:username>/unfollow', methods=['POST'])
@login_required
def unfollow(username):
    user = db.session.scalar(db.select(User).where(User.username == username))
    if not user:
        abort(404)

    current_user.unfollow(user)
    db.session.commit()
    flash(f'Ви відписалися від {user.username}.', 'info')
    return redirect(request.referrer or url_for('users.user_profile', username=username))


@users_bp.route('/<string:username>/followers')
def user_followers(username):
    user = db.session.scalar(
        db.select(User).options(selectinload(User.followers)).where(User.username == username)
    )
    if not user:
        abort(404)
    return render_template(
        'users/follow_list.html',
        profile_user=user,
        users=user.followers,
        title=f'Підписники {user.username}'
    )


@users_bp.route('/<string:username>/following')
def user_following(username):
    user = db.session.scalar(
        db.select(User).options(selectinload(User.followed)).where(User.username == username)
    )
    if not user:
        abort(404)
    return render_template(
        'users/follow_list.html',
        profile_user=user,
        users=user.followed,
        title=f'Підписки {user.username}'
    )
