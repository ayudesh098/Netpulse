from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION, MONGODB_DB_NAME
from app.db.collections import ensure_indexes
from app.db.mongo import close_mongo_client, get_db


def main() -> None:
    try:
        db = get_db()
        ensure_indexes(db)

        collection_names = set(db.list_collection_names())
        expected_collections = {DEVICES_COLLECTION, ALERTS_COLLECTION}
        missing_collections = expected_collections - collection_names
        if missing_collections:
            raise RuntimeError(f"MongoDB collections were not created: {sorted(missing_collections)}")

        device_indexes = db[DEVICES_COLLECTION].index_information()
        device_id_index = device_indexes.get("device_id_1")
        if device_id_index is None or device_id_index.get("unique") is not True:
            raise RuntimeError("The unique devices.device_id index was not created")

        print(f"Database: {MONGODB_DB_NAME}")
        print(f"Collections: {', '.join(sorted(expected_collections))}")
        print(f"Unique index: {device_id_index}")
    finally:
        close_mongo_client()


if __name__ == "__main__":
    main()