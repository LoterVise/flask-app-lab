import unittest
from app import create_app, db, bcrypt, mail
from app.posts.models import Post
from app.users.models import User


class ExtraFeaturesTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.app.config["POSTS_PER_PAGE"] = 2
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            hashed = bcrypt.generate_password_hash("password123").decode("utf-8")
            u1 = User(username="alice", email="alice@example.com", password=hashed, bio="Flask fan", location="Kyiv")
            u2 = User(username="bob", email="bob@example.com", password=hashed, bio="Python dev", location="Lviv")
            db.session.add_all([u1, u2])
            db.session.commit()
            self.u1_id = u1.id
            self.u2_id = u2.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def login(self, email="bob@example.com", password="password123"):
        return self.client.post("/users/login", data={
            "email": email,
            "password": password
        }, follow_redirects=True)

    def test_pagination_on_posts_feed(self):
        with self.app.app_context():
            for i in range(1, 6):
                db.session.add(Post(title=f"Post #{i}", content=f"Content {i}", is_active=True, user_id=self.u1_id))
            db.session.commit()

        res_p1 = self.client.get("/post?page=1")
        self.assertEqual(res_p1.status_code, 200)
        self.assertIn(b"page=2", res_p1.data)

        res_p3 = self.client.get("/post?page=3")
        self.assertEqual(res_p3.status_code, 200)
        self.assertIn(b"Post #", res_p3.data)

    def test_search_posts_and_users_with_pagination(self):
        with self.app.app_context():
            for i in range(1, 4):
                db.session.add(Post(title=f"Python Guide {i}", content="Learn Flask", is_active=True, user_id=self.u1_id))
            db.session.add(Post(title="Cooking Recipe", content="Borscht", is_active=True, user_id=self.u1_id))
            db.session.commit()

        # Пошук публікацій (сторінка 1 та 2)
        res_posts = self.client.get("/search?q=Python&type=posts&page=1")
        self.assertEqual(res_posts.status_code, 200)
        self.assertIn(b"Python Guide", res_posts.data)
        self.assertNotIn(b"Cooking Recipe", res_posts.data)
        self.assertIn(b"page=2", res_posts.data)

        # Пошук користувачів
        res_users = self.client.get("/search?q=Kyiv&type=users")
        self.assertEqual(res_users.status_code, 200)
        self.assertIn(b"alice", res_users.data)
        self.assertNotIn(b"bob", res_users.data)

    def test_markdown_rendering_and_xss_sanitization(self):
        with self.app.app_context():
            p = Post(
                title="Markdown Post",
                content="**Bold text** and <script>alert('xss')</script>",
                is_active=True,
                user_id=self.u1_id
            )
            db.session.add(p)
            db.session.commit()
            post_id = p.id

        res = self.client.get(f"/post/{post_id}")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"<strong>Bold text</strong>", res.data)
        self.assertNotIn(b"<script>", res.data)

    def test_email_notifications_on_follow_like_comment(self):
        with self.app.app_context():
            p = Post(title="Alice Post", content="Hello", is_active=True, user_id=self.u1_id)
            db.session.add(p)
            db.session.commit()
            post_id = p.id

        self.login("bob@example.com")

        with mail.record_messages() as outbox:
            # 1. Підписка на alice -> 1 лист
            self.client.post("/users/alice/follow", follow_redirects=True)
            # 2. Лайк поста alice -> 2-й лист
            self.client.post(f"/post/{post_id}/like", follow_redirects=True)
            # 3. Коментар до поста alice -> 3-й лист
            self.client.post(f"/post/{post_id}/comments", data={"body": "Great!"}, follow_redirects=True)

            self.assertEqual(len(outbox), 3)
            self.assertTrue(all(m.recipients == ["alice@example.com"] for m in outbox))


if __name__ == "__main__":
    unittest.main()
