"""Run the FastAPI server via `python -m bondengine.api`."""

import uvicorn


def main() -> None:
    uvicorn.run("bondengine.api.app:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()
