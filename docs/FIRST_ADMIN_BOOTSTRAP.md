# First Administrator Bootstrap

This document describes the controlled, one-time procedure for creating the
first administrator account in the Beyond XI backend.

## Guarantees

* There is no public administrator registration.
* Signup requests never contain a role; every self-registered user is `user`.
* No administrator password is hardcoded in source code or configuration.
* The bootstrap script cannot promote an arbitrary existing user.
* The bootstrap script refuses to run if an administrator already exists.

## Prerequisites

* A configured MongoDB instance (`MONGODB_URI`, `MONGODB_DATABASE`).
* The backend dependencies installed (`pip install -r backend/requirements.txt`).

## Procedure

1. Generate a strong administrator password outside of this repository (for
   example with a password manager). Do not write it into any file.

2. Source the required values into the shell environment only (never commit
   them):

   ```powershell
   $env:ADMIN_EMAIL="admin@example.com"
   $env:ADMIN_PASSWORD="<strong-password>"
   $env:ADMIN_FULL_NAME="Site Administrator"
   ```

3. Run the bootstrap script with the confirmation token set:

   ```powershell
   $env:BEYOND_XI_BOOTSTRAP_ADMIN="1"
   .\.venv\Scripts\python.exe -m scripts.bootstrap_admin
   ```

   The script must be run from the repository root so `backend` is importable.

4. Unset the shell variables when done so the password does not linger in the
   shell history/environment:

   ```powershell
   $env:ADMIN_PASSWORD=""
   ```

## What the script does

`backend/scripts/bootstrap_admin.py`:

1. Requires `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and `ADMIN_FULL_NAME` from the
   environment, plus `BEYOND_XI_BOOTSTRAP_ADMIN=1` as an explicit confirmation
   token so it cannot run accidentally.
2. Connects to MongoDB using the configured settings.
3. Refuses to create an account if an administrator already exists.
4. Refuses to promote an existing user: if `ADMIN_EMAIL` is already registered,
   it exits without modifying that account.
5. Creates a new user (self-registration always assigns role `user`), hashes the
   password with bcrypt, then explicitly assigns role `admin` to that new
   account only.
6. Never prints or logs the administrator password.

## Repeat runs

Running the script a second time is a no-op that exits with a non-zero status
once an administrator exists. It never creates duplicate administrators.

## Revoking administrator access

Administrator status is stored in the `users` collection (`role` field). Revoke
access by deleting or updating that account through the same controlled
administrative channel. There is no self-service role change.
