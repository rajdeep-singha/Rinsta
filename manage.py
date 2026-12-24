#!/usr/bin/env python3
"""Who may sign in. Uses the same STORE settings as the API.

    python manage.py adduser someone@gmail.com "Their Name"
    python manage.py users
    python manage.py removeuser someone@gmail.com

The list is config/users.json in the store. The site picks a change up within
half a minute. To change the live site from this machine, point it at the
bucket: STORE=r2 python manage.py users
"""
import sys

from api import auth, files
from cricreel import config


def main(argv):
    cmd = argv[0] if argv else ""
    email = argv[1].strip().lower() if len(argv) > 1 else ""
    data = files.read_setting(auth.USERS_FILE, {})
    where = f"bucket {config.R2_BUCKET}" if files.REMOTE else "this machine only (STORE=local)"
    if cmd == "users":
        for address, person in sorted(data.items()):
            print(f"{address}  {person.get('name', '')}".rstrip())
        print(f"{len(data)} with access, in {where}")
    elif cmd == "adduser" and "@" in email.strip("@"):
        data[email] = {"name": " ".join(argv[2:]).strip()}
        files.write_setting(auth.USERS_FILE, data)
        print(f"{email} can sign in. Saved in {where}")
    elif cmd == "removeuser" and email:
        if email not in data:
            sys.exit(f"{email} is not on the list")
        del data[email]
        files.write_setting(auth.USERS_FILE, data)
        print(f"{email} removed. Saved in {where}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
