from flask import Blueprint

bp = Blueprint("main", __name__)

from . import routes  # noqa: E402,F401  (registers the routes on bp)
from . import review  # noqa: E402,F401
