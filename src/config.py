"""Username persistence backed by setting.ini (configparser).

The file lives next to the scripts; every accepted keystroke is written back
so the name survives any exit path.
"""
import configparser
import os

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "setting.ini")
SECTION = "User"
KEY = "username"

_username = ""


def use_file(path):
    """Point the store at another ini file and reload the username."""
    global FILE, _username
    FILE = path
    _username = load_username()


def load_username():
    parser = configparser.ConfigParser()
    parser.read(FILE, encoding="utf-8")
    return parser.get(SECTION, KEY, fallback="")


def username():
    return _username


def set_username(name):
    """Update the in-memory username and persist it to the ini file."""
    global _username
    _username = name
    save_username(name)


def save_username(name):
    parser = configparser.ConfigParser()
    parser.read(FILE, encoding="utf-8")
    if not parser.has_section(SECTION):
        parser.add_section(SECTION)
    parser.set(SECTION, KEY, name)
    with open(FILE, "w", encoding="utf-8") as handle:
        parser.write(handle)


_username = load_username()