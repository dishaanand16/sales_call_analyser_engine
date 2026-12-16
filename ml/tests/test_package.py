import subprocess
import sys


def test_package_does_not_import_web_stack() -> None:
    code = "import sys, sales_ml; assert not {'fastapi', 'sqlalchemy', 'celery'} & set(sys.modules)"
    subprocess.run([sys.executable, "-c", code], check=True)  # noqa: S603
