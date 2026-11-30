# Device API

Install the dependencies and start the development server:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API uses an in-memory repository, so device data resets when the process restarts.