from pymongo import MongoClient
from pymongo.database import Database

from app.config import MONGODB_DB_NAME, MONGODB_URI


class MongoClientProvider:
    def __init__(self, uri: str = MONGODB_URI, database_name: str = MONGODB_DB_NAME) -> None:
        self._uri = uri
        self._database_name = database_name
        self._client: MongoClient | None = None

    def get_client(self) -> MongoClient:
        if self._client is None:
            self._client = MongoClient(self._uri)
        return self._client

    def get_database(self) -> Database:
        return self.get_client().get_database(self._database_name)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None


mongo_client_provider = MongoClientProvider()


def get_mongo_client() -> MongoClient:
    return mongo_client_provider.get_client()


def get_database() -> Database:
    return mongo_client_provider.get_database()


def get_db() -> Database:
    return get_database()


def close_mongo_client() -> None:
    mongo_client_provider.close()