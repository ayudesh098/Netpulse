import os

from dotenv import load_dotenv
from sqlalchemy import URL

load_dotenv()


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    url = URL.create(
        drivername="mysql+pymysql",
        username=os.getenv("DB_USER", "netpulse"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "netpulse"),
    )
    return url.render_as_string(hide_password=False)


DATABASE_URL = get_database_url()
DEVICE_REPOSITORY = os.getenv("DEVICE_REPOSITORY", "memory").strip().lower()