import datetime
from db import conectar_db

def obtener_columnas(cursor, tabla):
    cursor.execute(f"SHOW COLUMNS FROM `{tabla}`")
    return [fila['Field'] for fila in cursor.fetchall()]

def detectar_pk(cursor, tabla):
    cursor.execute(f"SHOW COLUMNS FROM `{tabla}`")
    for fila in cursor.fetchall():
        if fila['Key'] == 'PRI':
            return fila['Field']
    return None

def elegir_columna(columnas, candidatas):
    for c in candidatas:
        if c in columnas:
            return c
    return None

def asegurar_columna_fecha_jornada(cursor):
    cols = obtener_columnas(cursor, 'jornada_laboral')
    if 'fecha' not in cols:
        cursor.execute("ALTER TABLE jornada_laboral ADD COLUMN fecha DATE NULL AFTER rut_trabajador")

def registrar_auditoria(cursor, rut_admin, accion, detalle):
    cols = obtener_columnas(cursor, 'registro_auditoria')
    datos = {}

    if 'rut_administrador' in cols:
        datos['rut_administrador'] = rut_admin

    col_accion = elegir_columna(cols, ['accion', 'tipo_accion', 'evento'])
    if col_accion:
        datos[col_accion] = accion[:100]

    col_detalle = elegir_columna(cols, ['detalle', 'motivo', 'descripcion', 'observacion'])
    if col_detalle:
        datos[col_detalle] = detalle[:255]

    col_fecha = elegir_columna(cols, ['fecha_hora', 'fecha', 'fecha_registro'])
    if col_fecha:
        datos[col_fecha] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    if datos:
        campos = ', '.join(f"`{k}`" for k in datos.keys())
        placeholders = ', '.join(['%s'] * len(datos))
        cursor.execute(
            f"INSERT INTO registro_auditoria ({campos}) VALUES ({placeholders})",
            tuple(datos.values())
        )