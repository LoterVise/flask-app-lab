import unittest
from app import create_app, db, bcrypt
from app.posts.models import Post, Comment, PostLike
from app.users.models import User


class PostTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            hashed = bcrypt.generate_password_hash("password123").decode("utf-8")
            self.user1 = User(username="author1", email="author1@example.com", password=hashed)
            self.user2 = User(username="otheruser", email="other@example.com", password=hashed)
            db.session.add_all([self.user1, self.user2])
            db.session.commit()
            self.user1_id = self.user1.id
            self.user2_id = self.user2.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def login(self, email="author1@example.com", password="password123"):
        return self.client.post("/users/login", data={
            "email": email,
            "password": password
        }, follow_redirects=True)

    def test_create_post_requires_login(self):
        response = self.client.post("/post/create", data={
            "title": "Anon post",
            "content": "Should redirect",
            "category": "news"
        })
        self.assertEqual(response.status_code, 302)

    def test_create_post(self):
        self.login()
        response = self.client.post("/post/create", data={
            "title": "My first post",
            "content": "This is TDD!",
            "category": "news",
            "is_active": "y"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Post added successfully", response.data)

        with self.app.app_context():
            post = db.session.scalar(db.select(Post).where(Post.title == "My first post"))
            self.assertIsNotNone(post)
            self.assertEqual(post.user_id, self.user1_id)

    def test_list_and_detail_post(self):
        with self.app.app_context():
            p = Post(title="Detail Test", content="Full description", is_active=True, user_id=self.user1_id)
            db.session.add(p)
            db.session.commit()
            post_id = p.id

        res_list = self.client.get("/post")
        self.assertEqual(res_list.status_code, 200)
        self.assertIn(b"Detail Test", res_list.data)

        res_detail = self.client.get(f"/post/{post_id}")
        self.assertEqual(res_detail.status_code, 200)
        self.assertIn(b"Full description", res_detail.data)

    def test_update_and_delete_post_ownership(self):
        with self.app.app_context():
            p = Post(title="Old Title", content="Old Content", user_id=self.user1_id)
            db.session.add(p)
            db.session.commit()
            post_id = p.id

        # Інший користувач не може редагувати чи видаляти
        self.login("other@example.com")
        res_edit_403 = self.client.post(f"/post/{post_id}/update", data={
            "title": "Hacked",
            "content": "Hacked",
            "category": "tech"
        })
        self.assertEqual(res_edit_403.status_code, 403)

        res_del_403 = self.client.post(f"/post/{post_id}/delete")
        self.assertEqual(res_del_403.status_code, 403)

        # Власник може редагувати і видаляти
        self.client.get("/users/logout")
        self.login("author1@example.com")

        res_edit = self.client.post(f"/post/{post_id}/update", data={
            "title": "Updated Title",
            "content": "Updated Content",
            "category": "tech",
            "is_active": "y"
        }, follow_redirects=True)
        self.assertEqual(res_edit.status_code, 200)
        self.assertIn(b"Post updated successfully", res_edit.data)

        res_del = self.client.post(f"/post/{post_id}/delete", follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIn(b"Post deleted successfully", res_del.data)

        with self.app.app_context():
            self.assertIsNone(db.session.get(Post, post_id))

    def test_comments_crud_and_permissions(self):
        with self.app.app_context():
            p = Post(title="Post with comments", content="Body", user_id=self.user1_id)
            db.session.add(p)
            db.session.commit()
            post_id = p.id

        self.login("other@example.com")
        res_add = self.client.post(f"/post/{post_id}/comments", data={
            "body": "Nice post!"
        }, follow_redirects=True)
        self.assertEqual(res_add.status_code, 200)
        self.assertIn(b"Nice post!", res_add.data)

        with self.app.app_context():
            comment = db.session.scalar(db.select(Comment).where(Comment.post_id == post_id))
            self.assertIsNotNone(comment)
            comment_id = comment.id

        # Редагування коментаря автором коментаря
        res_edit = self.client.post(f"/comments/{comment_id}/edit", data={
            "body": "Updated comment!"
        }, follow_redirects=True)
        self.assertEqual(res_edit.status_code, 200)
        self.assertIn(b"Updated comment!", res_edit.data)

        # Автор поста не може редагувати чужий коментар, але може видалити його
        self.client.get("/users/logout")
        self.login("author1@example.com")
        self.assertEqual(self.client.post(f"/comments/{comment_id}/edit", data={"body": "Nope"}).status_code, 403)
        res_del = self.client.post(f"/comments/{comment_id}/delete", follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)

        with self.app.app_context():
            self.assertIsNone(db.session.get(Comment, comment_id))

    def test_toggle_like(self):
        with self.app.app_context():
            p = Post(title="Likeable", content="Body", user_id=self.user1_id)
            db.session.add(p)
            db.session.commit()
            post_id = p.id

        self.login("other@example.com")
        # Ставимо лайк
        res_like = self.client.post(f"/post/{post_id}/like", follow_redirects=True)
        self.assertEqual(res_like.status_code, 200)
        with self.app.app_context():
            like = db.session.get(PostLike, (self.user2_id, post_id))
            self.assertIsNotNone(like)

        # Повторний POST знімає лайк
        self.client.post(f"/post/{post_id}/like", follow_redirects=True)
        with self.app.app_context():
            like = db.session.get(PostLike, (self.user2_id, post_id))
            self.assertIsNone(like)

    def test_profile_and_follow_flow(self):
        self.login("author1@example.com")

        # Редагування профілю
        res_edit = self.client.post("/users/account/edit", data={
            "username": "author1",
            "email": "author1@example.com",
            "location": "Kyiv",
            "bio": "Python developer"
        }, follow_redirects=True)
        self.assertEqual(res_edit.status_code, 200)
        self.assertIn(b"Kyiv", res_edit.data)
        self.assertIn(b"Python developer", res_edit.data)

        # Підписка на otheruser
        res_follow = self.client.post("/users/otheruser/follow", follow_redirects=True)
        self.assertEqual(res_follow.status_code, 200)
        with self.app.app_context():
            u1 = db.session.get(User, self.user1_id)
            u2 = db.session.get(User, self.user2_id)
            self.assertTrue(u1.is_following(u2))
            self.assertEqual(u2.followers_count, 1)

        # Відписка
        self.client.post("/users/otheruser/unfollow", follow_redirects=True)
        with self.app.app_context():
            u1 = db.session.get(User, self.user1_id)
            u2 = db.session.get(User, self.user2_id)
            self.assertFalse(u1.is_following(u2))
            self.assertEqual(u2.followers_count, 0)

    def test_404_not_found(self):
        response = self.client.get("/post/999999")
        self.assertEqual(response.status_code, 404)
        self.assertIn(b"404", response.data)


if __name__ == "__main__":
    unittest.main()
