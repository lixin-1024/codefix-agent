# Buggy FastAPI App

This tiny app is intentionally broken for CodeFix Agent demos.

## Expected behavior

`POST /register` creates a user. If the same email is registered twice, the API should return `HTTP 409`.

## Current bug

The domain layer raises `ValueError` for duplicate email, but the FastAPI route does not translate it into an HTTP response. The duplicate-email test currently fails.

## Run

```bash
python -m pytest
```
