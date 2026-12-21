"""
Project package initialization.
Enables PyMySQL as a drop-in MySQLdb replacement when MySQL database mode is selected.
"""

import os

if os.environ.get("DB_ENGINE", "sqlite").lower() == "mysql":
    try:
        import pymysql

        pymysql.install_as_MySQLdb()
    except ImportError:
        pass
