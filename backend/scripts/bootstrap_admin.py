"""Create the first administrator account (one-time bootstrap).

This is a trusted, one-time administrative procedure. It is the ONLY supported
way to create an administrator account:

* There is no public admin registration.
* Signup requests never contain a role; every self-registered user is "user".
* No admin password is hardcoded here or in configuration.
* The script refuses to promote an existing user and refuses to run when an
  administrator already exists, so it cannot accidentally promote arbitrary
  accounts.

Required environment variables (never commit these values):

    ADMIN_EMAIL       Email address of the first administrator.
    ADMIN_PASSWORD    Password for the first administrator.
    ADMIN_FULL_NAME   Display name of the first administrator.

Run only after setting the confirmation token:

    BEYOND_XI_BOOTSTRAP_ADMIN=1 python -m scripts.bootstrap_admin

Example (PowerShell, secrets sourced from a secret manager or local shell):

    $env:ADMIN_EMAIL="admin@example.com"
    $env:ADMIN_PASSWORD="<strong-password>"
    $env:ADMIN_FULL_NAME="Site Administrator"
    $env:BEYOND_XI_BOOTSTRAP_ADMIN="1"
    python -m scripts.bootstrap_admin
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.repositories.users import COLLECTION, UserRepository

logger = logging.getLogger(__name__)

CONFIRM_TOKEN = "BEYOND_XI_BOOTSTRAP_ADMIN"
REQUIRED_VARS = ("ADMIN_EMAIL", "ADMIN_PASSWORD", "ADMIN_FULL_NAME")
MIN_ADMIN_PASSWORD_LENGTH = 8


def _load_bootstrap_values() -> dict[str, str]:
    missing = [name for name in REQUIRED_VARS if not os.environ.get(name)]
    if missing:
        raise SystemExit(
            "Missing required environment variables: " + ", ".join(missing)
        )
    if os.environ.get(CONFIRM_TOKEN) != "1":
        raise SystemExit(
            f"Set {CONFIRM_TOKEN}=1 to confirm first-admin bootstrap. "
            "This is a one-time administrative action."
        )
    return {name: os.environ[name] for name in REQUIRED_VARS}


async def bootstrap(settings: Settings | None = None) -> int:
    resolved = settings or Settings()
    configure_logging(resolved.log_level)

    values = _load_bootstrap_values()
    email = values["ADMIN_EMAIL"].strip().lower()
    password = values["ADMIN_PASSWORD"]
    full_name = values["ADMIN_FULL_NAME"].strip()

    if not email:
        raise SystemExit("ADMIN_EMAIL must not be empty")
    if not full_name:
        raise SystemExit("ADMIN_FULL_NAME must not be empty")
    if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
        raise SystemExit(
            f"ADMIN_PASSWORD must be at least {MIN_ADMIN_PASSWORD_LENGTH} characters"
        )

    client = AsyncMongoClient(
        resolved.mongodb_uri.get_secret_value(),
        serverSelectionTimeoutMS=resolved.mongodb_server_selection_timeout_ms,
    )
    database: AsyncDatabase[dict[str, Any]] = client[resolved.mongodb_database]

    try:
        repository = UserRepository(database)

        # Never create a second administrator and never promote an existing
        # user; both would let arbitrary accounts be elevated.
        if await database[COLLECTION].find_one({"role": "admin"}) is not None:
            logger.info("An administrator already exists; refusing to create another.")
            return 1

        if await repository.find_by_email(email) is not None:
            logger.error(
                "Email %s is already registered; refusing to promote an existing user.",
                email,
            )
            return 1

        # Self-registration always assigns role "user". The bootstrap script
        # explicitly assigns role "admin" to the newly created account only.
        await repository.create_user(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
        )
        await database[COLLECTION].update_one(
            {"email": email}, {"$set": {"role": "admin"}}
        )
        logger.info("First administrator created for %s.", email)
        return 0
    finally:
        await client.close()


def main() -> None:
    raise SystemExit(asyncio.run(bootstrap()))


if __name__ == "__main__":
    main()
