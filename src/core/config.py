"""Stores the username in user_data/setting.ini."""
import configparser
import os

SECTION = "User"
KEY = "username"
FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "user_data",
    "setting.ini",
)

_username = ""


def use_file(path):
    """Point the store at another ini file (used by tests)."""
    global FILE
    FILE = path
    load_username()


def load_username():
    global _username
    parser = configparser.ConfigParser()
    parser.read(FILE, encoding="utf-8")
    _username = parser.get(SECTION, KEY, fallback="")
    return _username


def username():
    return _username


def set_username(name):
    global _username
    _username = name
    save_username()


def save_username():
    directory = os.path.dirname(FILE)
    if directory:
        os.makedirs(directory, exist_ok=True)
    parser = configparser.ConfigParser()
    parser.read(FILE, encoding="utf-8")
    if not parser.has_section(SECTION):
        parser.add_section(SECTION)
    parser.set(SECTION, KEY, _username)
    with open(FILE, "w", encoding="utf-8") as handle:
        parser.write(handle)


_username = load_username()