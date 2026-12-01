import os
import mysql.connector
from config import Config

def conectar_db():
    return mysql.connector.connect(
        host=Config.DB_HOST,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME
    )

def inicializar_bd():
    # Conecta primero al servidor MySQL sin elegir base de datos para crear 'minimarket' si no existe
    conexion = mysql.connector.connect(
        host=Config.DB_HOST,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD
    )
    cursor = conexion.cursor()
    ruta_sql = os.path.join(os.path.dirname(__file__), 'database', 'creacion_bd.sql')

    with open(ruta_sql, 'r', encoding='utf-8') as archivo:
        comandos = archivo.read().split(';')
        for comando in comandos:
            if comando.strip():
                cursor.execute(comando)

    conexion.commit()
    cursor.close()
    conexion.close()