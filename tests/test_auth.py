import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from store import Store


class TestAuth(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.store.create_user("pouria", "secret-pass", "admin")
        self.store.create_user("inspector1", "secret-pass", "inspector")
        self.store.create_user("viewer1", "secret-pass", "viewer")

    def tearDown(self):
        self.store.close()

    def test_authenticate(self):
        user = self.store.authenticate("pouria", "secret-pass")
        self.assertEqual(user["role"], "admin")
        self.assertIsNone(self.store.authenticate("pouria", "wrong-pass"))
        self.assertIsNone(self.store.authenticate("nobody", "secret-pass"))

    def test_password_not_stored_plain(self):
        row = self.store.conn.execute(
            "SELECT password_hash FROM users WHERE username = 'pouria'"
        ).fetchone()
        self.assertNotIn("secret-pass", row["password_hash"])
        self.assertTrue(row["password_hash"].startswith("pbkdf2$"))

    def test_duplicate_and_weak_password(self):
        with self.assertRaises(ValueError):
            self.store.create_user("pouria", "another-pass", "viewer")
        with self.assertRaises(ValueError):
            self.store.create_user("new", "short", "viewer")

    def test_permissions(self):
        self.assertTrue(Store.can("viewer", "view"))
        self.assertFalse(Store.can("viewer", "entry"))
        self.assertTrue(Store.can("inspector", "entry"))
        self.assertFalse(Store.can("inspector", "ncr"))
        self.assertTrue(Store.can("quality", "ncr"))
        self.assertTrue(Store.can("admin", "admin"))
        self.assertFalse(Store.can("quality", "admin"))

    def test_session_lifecycle(self):
        user = self.store.authenticate("inspector1", "secret-pass")
        token = self.store.create_session(user["id"])
        self.assertEqual(
            self.store.user_for_session(token)["username"], "inspector1")
        self.store.delete_session(token)
        self.assertIsNone(self.store.user_for_session(token))

    def test_deactivated_user_loses_access(self):
        user = self.store.authenticate("viewer1", "secret-pass")
        token = self.store.create_session(user["id"])
        self.store.set_user_active(user["id"], False)
        self.assertIsNone(self.store.user_for_session(token))
        self.assertIsNone(self.store.authenticate("viewer1", "secret-pass"))


if __name__ == "__main__":
    unittest.main()


class TestUserManagement(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.admin = self.store.create_user("admin", "admin-pass", "admin")
        self.user = self.store.create_user("op1", "operator-pass", "inspector")

    def test_change_role(self):
        self.store.set_user_role(self.user, "quality")
        roles = {u["username"]: u["role"] for u in self.store.list_users()}
        self.assertEqual(roles["op1"], "quality")
        with self.assertRaises(ValueError):
            self.store.set_user_role(self.user, "superuser")

    def test_reset_password_kills_sessions(self):
        token = self.store.create_session(self.user)
        self.store.set_user_password(self.user, "new-password")
        self.assertIsNone(self.store.user_for_session(token))
        self.assertIsNone(self.store.authenticate("op1", "operator-pass"))
        self.assertIsNotNone(self.store.authenticate("op1", "new-password"))

    def test_active_admin_count(self):
        self.assertEqual(self.store.active_admin_count(), 1)
        self.store.set_user_active(self.admin, False)
        self.assertEqual(self.store.active_admin_count(), 0)
