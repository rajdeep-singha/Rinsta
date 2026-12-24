#!/usr/bin/env python3
"""Who may sign in. Uses the same STORE settings as the API.

    python manage.py adduser "Their Name" --email someone@gmail.com [--admin]
    python manage.py users
    python manage.py removeuser someone@gmail.com

An admin sees every match. Everyone else sees the matches they opened.
The list is config/users.json in the store. The site picks a change up within
half a minute. To change the live site from this machine, point it at the
bucket: STORE=r2 python manage.py users
"""
import sys

from api import auth, files
from cricreel import config


def email_of(argv):
    """Pull --email VALUE out of the arguments. Returns (remaining, email)."""
    rest, email = [], ""
    i = 0
    while i < len(argv):
        if argv[i] == "--email" and i + 1 < len(argv):
            email = argv[i + 1].strip().lower()
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    return rest, email


def main(argv):
    cmd = argv[0] if argv else ""
    data = files.read_setting(auth.USERS_FILE, {})
    where = f"bucket {config.R2_BUCKET}" if files.REMOTE else "this machine only (STORE=local)"
    if cmd == "users":
        for address, person in sorted(data.items()):
            print(f"{person.get('name') or address}{' (admin)' if person.get('admin') else ''}: {address}")
        print(f"{len(data)} with access, in {where}")
    elif cmd == "adduser":
        rest, email = email_of(argv[1:])
        name = " ".join(arg for arg in rest if not arg.startswith("--")).strip()
        if not name or "@" not in email.strip("@"):
            sys.exit('usage: manage.py adduser "NAME" --email someone@gmail.com [--admin]')
        data[email] = {"name": name, "admin": "--admin" in rest}
        files.write_setting(auth.USERS_FILE, data)
        print(f"{name} can sign in with {email}{' as an admin' if data[email]['admin'] else ''}. Saved in {where}")
    elif cmd == "removeuser" and len(argv) > 1:
        email = argv[1].strip().lower()
        if email not in data:
            sys.exit(f"{email} is not on the list")
        del data[email]
        files.write_setting(auth.USERS_FILE, data)
        print(f"{email} removed. Saved in {where}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
