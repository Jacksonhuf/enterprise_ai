from cognitive_platform.db import get_connection


def test_mysql_connection():
    connection = get_connection()
    try:
        assert connection.is_connected()
    finally:
        connection.close()
