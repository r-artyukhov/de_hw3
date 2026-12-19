import os
import subprocess

from superset import security_manager
from superset.app import create_app


subprocess.run(["superset", "db", "upgrade"], check=True)
subprocess.run(["superset", "init"], check=True)

app = create_app()
with app.app_context():
    username = os.environ["SUPERSET_ADMIN_USERNAME"]
    if not security_manager.find_user(username=username):
        user = security_manager.add_user(
            username=username,
            first_name="Potter",
            last_name="Admin",
            email="admin@example.org",
            role=security_manager.find_role("Admin"),
            password=os.environ["SUPERSET_ADMIN_PASSWORD"],
        )
        if not user:
            raise RuntimeError("Не удалось создать администратора Superset")
    print("Superset: миграции, роли и администратор готовы")
