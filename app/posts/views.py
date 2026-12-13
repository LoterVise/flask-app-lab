from datetime import datetime
from flask import render_template, request, redirect, url_for, flash, abort, current_app
from flask_login import login_required, current_user
from sqlalchemy.orm import selectinload
from app import db
from app.email import send_notification_email
from . import post_bp
from .models import Post, Tag, Comment, PostLike
from .forms import PostForm, CommentForm


@post_bp.route('/post')
def all_posts():
    feed = request.args.get('feed', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('POSTS_PER_PAGE', 6)

    stmt = (
        db.select(Post)
        .options(
            selectinload(Post.user),
            selectinload(Post.tags),
            selectinload(Post.likes),
            selectinload(Post.comments),
        )
        .where(Post.is_active.is_(True))
        .order_by(Post.posted.desc())
    )

    if feed == 'following' and current_user.is_authenticated:
        followed_ids = [u.id for u in current_user.followed]
        if followed_ids:
            stmt = stmt.where(Post.user_id.in_(followed_ids))
        else:
            return render_template('posts.html', posts=[], pagination=None, feed=feed)

    pagination = db.paginate(stmt, page=page, per_page=per_page, error_out=False)
    return render_template('posts.html', posts=pagination.items, pagination=pagination, feed=feed)


@post_bp.route('/post/create', methods=['GET', 'POST'])
@login_required
def add_post():
    form = PostForm()
    if form.validate_on_submit():
        selected_tags = (
            db.session.scalars(db.select(Tag).where(Tag.id.in_(form.tags.data))).all()
            if form.tags.data else []
        )
        new_post = Post(
            title=form.title.data,
            content=form.content.data,
            is_active=form.is_active.data,
            posted=form.publish_date.data or datetime.utcnow(),
            category=form.category.data,
            user_id=current_user.id,
            tags=selected_tags
        )
        db.session.add(new_post)
        db.session.commit()
        flash("Post added successfully", "success")
        return redirect(url_for('posts.all_posts'))

    return render_template('add_post.html', form=form, title="Створити новий пост")


@post_bp.route('/post/<int:id>')
def detail_post(id):
    post = db.session.scalar(
        db.select(Post)
        .options(
            selectinload(Post.user),
            selectinload(Post.tags),
            selectinload(Post.likes),
            selectinload(Post.comments).selectinload(Comment.user),
        )
        .where(Post.id == id)
    )
    if not post:
        abort(404)
    comment_form = CommentForm()
    return render_template('detail_post.html', post=post, comment_form=comment_form)


@post_bp.route('/post/<int:id>/update', methods=['GET', 'POST'])
@login_required
def edit_post(id):
    post = db.session.get(Post, id)
    if not post:
        abort(404)
    if post.user_id != current_user.id:
        abort(403)

    form = PostForm(obj=post)
    if request.method == 'GET':
        form.publish_date.data = post.posted
        form.tags.data = [tag.id for tag in post.tags]

    if form.validate_on_submit():
        selected_tags = (
            db.session.scalars(db.select(Tag).where(Tag.id.in_(form.tags.data))).all()
            if form.tags.data else []
        )
        post.title = form.title.data
        post.content = form.content.data
        post.is_active = form.is_active.data
        post.category = form.category.data
        if form.publish_date.data:
            post.posted = form.publish_date.data
        post.tags = selected_tags
        post.updated_at = datetime.utcnow()

        db.session.commit()
        flash("Post updated successfully", "success")
        return redirect(url_for('posts.detail_post', id=post.id))

    return render_template('add_post.html', form=form, title="Редагувати пост")


@post_bp.route('/post/<int:id>/delete', methods=['GET', 'POST'])
@login_required
def delete_post(id):
    post = db.session.get(Post, id)
    if not post:
        abort(404)
    if post.user_id != current_user.id:
        abort(403)

    if request.method == 'POST':
        db.session.delete(post)
        db.session.commit()
        flash("Post deleted successfully", "danger")
        return redirect(url_for('posts.all_posts'))

    return render_template('delete_confirm.html', post=post)


@post_bp.route('/post/<int:id>/like', methods=['POST'])
@login_required
def toggle_like(id):
    post = db.session.get(Post, id)
    if not post:
        abort(404)

    existing_like = db.session.get(PostLike, (current_user.id, post.id))
    if existing_like:
        db.session.delete(existing_like)
        db.session.commit()
    else:
        db.session.add(PostLike(user_id=current_user.id, post_id=post.id))
        db.session.commit()
        if post.user and post.user_id != current_user.id:
            send_notification_email(
                to=post.user.email,
                subject=f'Новий лайк на публікацію "{post.title}"',
                body=f'Користувач {current_user.username} вподобав вашу публікацію "{post.title}".'
            )

    return redirect(request.referrer or url_for('posts.detail_post', id=post.id))


@post_bp.route('/post/<int:id>/comments', methods=['POST'])
@login_required
def add_comment(id):
    post = db.session.get(Post, id)
    if not post:
        abort(404)

    form = CommentForm()
    if form.validate_on_submit():
        comment = Comment(
            body=form.body.data,
            post_id=post.id,
            user_id=current_user.id
        )
        db.session.add(comment)
        db.session.commit()
        if post.user and post.user_id != current_user.id:
            send_notification_email(
                to=post.user.email,
                subject=f'Новий коментар до публікації "{post.title}"',
                body=f'Користувач {current_user.username} прокоментував вашу публікацію "{post.title}":\n\n{comment.body}'
            )
        flash("Коментар додано!", "success")
    else:
        flash("Коментар не може бути порожнім.", "danger")

    return redirect(url_for('posts.detail_post', id=post.id))


@post_bp.route('/comments/<int:comment_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_comment(comment_id):
    comment = db.session.get(Comment, comment_id)
    if not comment:
        abort(404)
    if comment.user_id != current_user.id:
        abort(403)

    form = CommentForm(obj=comment)
    if form.validate_on_submit():
        comment.body = form.body.data
        comment.updated_at = datetime.utcnow()
        db.session.commit()
        flash("Коментар оновлено!", "success")
        return redirect(url_for('posts.detail_post', id=comment.post_id))

    return render_template('edit_comment.html', form=form, comment=comment)


@post_bp.route('/comments/<int:comment_id>/delete', methods=['POST'])
@login_required
def delete_comment(comment_id):
    comment = db.session.get(Comment, comment_id)
    if not comment:
        abort(404)
    if comment.user_id != current_user.id and comment.post.user_id != current_user.id:
        abort(403)

    post_id = comment.post_id
    db.session.delete(comment)
    db.session.commit()
    flash("Коментар видалено.", "info")
    return redirect(url_for('posts.detail_post', id=post_id))
