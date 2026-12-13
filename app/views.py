import logging
from flask import render_template, request, redirect, url_for, flash, current_app
from sqlalchemy import or_
from sqlalchemy.orm import selectinload
from app import db
from .forms import ContactForm

contact_logger = logging.getLogger('contact')
contact_logger.setLevel(logging.INFO)
if not contact_logger.handlers:
    handler = logging.FileHandler('feedback.log', encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
    contact_logger.addHandler(handler)


def init_views(app):
    @app.route('/')
    @app.route('/home')
    def home():
        return render_template("index.html")

    @app.route('/resume')
    def resume():
        return render_template("resume.html")

    @app.route('/contact', methods=['GET', 'POST'])
    def contact():
        form = ContactForm()
        if form.validate_on_submit():
            contact_logger.info(
                f"Контактна форма: {form.name.data}, {form.email.data}, {form.phone.data}, {form.subject.data}, {form.message.data}"
            )
            flash("Ваше повідомлення успішно надіслано!", "success")
            return redirect(url_for('contact'))
        elif request.method == 'POST':
            flash("Помилка відправки форми. Перевірте введені дані.", "danger")
        return render_template("contact.html", form=form)

    @app.route('/search')
    def search():
        from app.posts.models import Post
        from app.users.models import User
 
        query = request.args.get('q', '').strip()
        search_type = request.args.get('type', 'posts')
        if search_type not in ('posts', 'users'):
            search_type = 'posts'
        page = request.args.get('page', 1, type=int)
        per_page = current_app.config.get('POSTS_PER_PAGE', 6)

        pagination = None
        posts_count = 0
        users_count = 0

        if query:
            pattern = f"%{query}%"
            posts_filter = (
                Post.is_active.is_(True),
                or_(Post.title.ilike(pattern), Post.content.ilike(pattern))
            )
            users_filter = or_(
                User.username.ilike(pattern),
                User.bio.ilike(pattern),
                User.location.ilike(pattern)
            )

            posts_count = db.session.scalar(
                db.select(db.func.count(Post.id)).where(*posts_filter)
            ) or 0
            users_count = db.session.scalar(
                db.select(db.func.count(User.id)).where(users_filter)
            ) or 0

            if search_type == 'users':
                stmt = (
                    db.select(User)
                    .options(selectinload(User.followers))
                    .where(users_filter)
                    .order_by(User.username.asc())
                )
            else:
                stmt = (
                    db.select(Post)
                    .options(
                        selectinload(Post.user),
                        selectinload(Post.tags),
                        selectinload(Post.likes),
                        selectinload(Post.comments),
                    )
                    .where(*posts_filter)
                    .order_by(Post.posted.desc())
                )

            pagination = db.paginate(stmt, page=page, per_page=per_page, error_out=False)

        return render_template(
            "search.html",
            query=query,
            search_type=search_type,
            pagination=pagination,
            posts_count=posts_count,
            users_count=users_count,
        )

    @app.route('/login')
    def login_redirect():
        return redirect(url_for('users.login'))

    @app.route('/profile')
    def profile_redirect():
        return redirect(url_for('users.account'))

    @app.route('/logout')
    def logout_redirect():
        return redirect(url_for('users.logout'))
