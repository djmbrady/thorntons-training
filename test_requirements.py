import unittest

class TestRequirements(unittest.TestCase):
    def setUp(self):
        with open('requirements.txt', 'r') as f:
            self.lines = [line.strip() for line in f if line.strip()]

    def test_flask_pinned(self):
        self.assertIn('flask==2.3.3', self.lines, "Flask should be pinned to 2.3.3")

    def test_other_packages_present(self):
        expected = {'gunicorn', 'psycopg2-binary', 'python-dotenv', 'openpyxl'}
        found = set(self.lines) - {'flask==2.3.3'}
        self.assertTrue(expected.issubset(found), "All other packages should be present")

if __name__ == '__main__':
    unittest.main()