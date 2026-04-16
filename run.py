"""
Asymmetric RPG Engine — server entry point.
Run: python run.py
"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "engine.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=["engine", "static"],
    )
