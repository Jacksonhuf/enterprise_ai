import mysql.connector
from mysql.connector import MySQLConnection
from cognitive_platform.config import get_mysql_config

def get_connection() -> MySQLConnection:
    return mysql.connector.connect(**get_mysql_config())