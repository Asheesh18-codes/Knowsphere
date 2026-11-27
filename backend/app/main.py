import fastapi

app = fastapi.FastAPI(title="KnowSphere API")


@app.get("/health")
def health_check():
    return {"status": "ok"}