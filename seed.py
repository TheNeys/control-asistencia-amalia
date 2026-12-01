from werkzeug.security import generate_password_hash
from db import conectar_db

def cargar_datos_iniciales():
    conexion = conectar_db()
    cursor = conexion.cursor()

    cursor.execute("SELECT COUNT(*) FROM trabajador")
    if cursor.fetchone()[0] == 0:
        clave_segura = generate_password_hash('1234')
        trabajadores_demo = [
            ('11111111-1', 'Administrador', 'General', 'Amalia', 'admin@amalia.cl', clave_segura, '1', '1'),
            ('22222222-2', 'Juan', 'Pérez', 'Gómez', 'jperez@amalia.cl', clave_segura, '2', '1'),
            ('33333333-3', 'María', 'González', 'López', 'mgonzalez@amalia.cl', clave_segura, '3', '1')
        ]
        sql = """
            INSERT INTO trabajador (rut, nombres, apellido_paterno, apellido_materno, correo_electronico, contrasena, id_perfil, estado)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.executemany(sql, trabajadores_demo)
        conexion.commit()

    cursor.execute("SELECT COUNT(*) FROM jornada_laboral")
    if cursor.fetchone()[0] == 0:
        cursor.execute("SELECT rut FROM trabajador WHERE estado = '1' AND id_perfil != '1'")
        ruts = [fila[0] for fila in cursor.fetchall()]
        for r in ruts:
            cursor.execute(
                "INSERT INTO jornada_laboral (rut_trabajador, hora_ingreso_prog, hora_salida_prog) VALUES (%s, '09:00:00', '18:00:00')",
                (r,)
            )
        conexion.commit()

    cursor.execute("SELECT COUNT(*) FROM feriados")
    if cursor.fetchone()[0] == 0:
        feriados_demo = [
            ('2026-01-01', 'Año Nuevo'),
            ('2026-05-01', 'Día Nacional del Trabajo'),
            ('2026-09-18', 'Independencia Nacional'),
            ('2026-09-19', 'Día de las Glorias del Ejército'),
            ('2026-12-25', 'Navidad')
        ]
        cursor.executemany("INSERT INTO feriados (fecha, descripcion) VALUES (%s, %s)", feriados_demo)
        conexion.commit()

    cursor.close()
    conexion.close()