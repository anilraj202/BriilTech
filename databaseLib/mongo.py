"""MongoDB placeholder. Not implemented yet.

To build it: connect with settings["MONGO_URL"] in __init__, then write every
method listed in base.py (sqlite.py shows a working example).
"""
from .base import Database


class MongoDatabase(Database):
    def __init__(self, settings):
        raise NotImplementedError("MongoDB is not implemented yet. Set DB_TYPE=sqlite in databaseLib/dbsettings.env.")
