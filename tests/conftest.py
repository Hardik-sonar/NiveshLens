import os

# Must be set before the application is imported anywhere in the test session.
os.environ["ENVIRONMENT"] = "test"
