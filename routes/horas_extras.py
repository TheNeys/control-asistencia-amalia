import datetime
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import conectar_db
from decorators import solo_admin
from db_helper import detectar_pk, registrar_auditoria

horas_extras_bp = Blueprint('horas_extras', __name__, url_prefix='/horas-extras')


@horas_extras_bp.route('/')
@solo_admin
def listar():
    q = request.args.get('q', '').strip()
    estado = request.args.get('estado', '').strip()
    hoy_iso = datetime.date.today().isoformat()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    pk_he = detectar_pk(cursor, 'horas_extraordinarias') or 'id_horas_extra'

    cursor.execute("""
        SELECT rut, nombres, apellido_paterno, apellido_materno
        FROM trabajador
        WHERE estado = '1' AND id_perfil != '1'
        ORDER BY apellido_paterno ASC, nombres ASC
    """)
    trabajadores = cursor.fetchall()

    sql = f"""
        SELECT he.*, a.fecha AS fecha_asistencia, a.rut_trabajador,
               t.nombres, t.apellido_paterno
        FROM horas_extraordinarias he
        INNER JOIN asistencia a ON he.id_asistencia = a.id_asistencia
        INNER JOIN trabajador t ON a.rut_trabajador = t.rut
        WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (a.rut_trabajador LIKE %s OR t.nombres LIKE %s OR t.apellido_paterno LIKE %s)"
        like_q = f"%{q}%"
        params.extend([like_q, like_q, like_q])
    if estado:
        sql += " AND he.estado_aprobacion = %s"
        params.append(estado)

    sql += f" ORDER BY he.`{pk_he}` DESC"
    cursor.execute(sql, tuple(params))
    lista = cursor.fetchall()
    for item in lista:
        item['id_pk'] = item.get(pk_he)

    cursor.close()
    conexion.close()

    return render_template(
        'horas_extras.html',
        horas_extras=lista,
        trabajadores=trabajadores,
        filtro_q=q,
        filtro_estado=estado,
        hoy_iso=hoy_iso
    )


@horas_extras_bp.route('/autorizar', methods=['POST'])
@solo_admin
def autorizar():
    rut_trabajador = request.form.get('rut_trabajador', '').strip()
    fecha_str = request.form.get('fecha', '').strip()
    horas_raw = request.form.get('cantidad_horas', '').strip().replace(',', '.')

    if not rut_trabajador or not fecha_str or not horas_raw:
        flash("Selecciona un trabajador, fecha y cantidad de horas extras.", "error")
        return redirect(url_for('horas_extras.listar'))

    try:
        fecha_obj = datetime.date.fromisoformat(fecha_str)
    except ValueError:
        flash("Fecha inválida.", "error")
        return redirect(url_for('horas_extras.listar'))

    try:
        cantidad_horas = round(float(horas_raw), 2)
    except ValueError:
        flash("Ingresa una cantidad de horas válida.", "error")
        return redirect(url_for('horas_extras.listar'))

    if cantidad_horas <= 0 or cantidad_horas > 12:
        flash("Las horas extras autorizadas deben ser mayores a 0 y hasta 12 horas.", "error")
        return redirect(url_for('horas_extras.listar'))

    rut_admin = session['rut_usuario']
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    # Buscar asistencia del trabajador en esa fecha para vincular id_asistencia
    cursor.execute(
        "SELECT id_asistencia FROM asistencia WHERE rut_trabajador = %s AND fecha = %s ORDER BY id_asistencia DESC LIMIT 1",
        (rut_trabajador, fecha_obj)
    )
    asist = cursor.fetchone()

    if asist:
        id_asistencia = asist['id_asistencia']
    else:
        cursor.execute(
            """
            INSERT INTO asistencia (rut_trabajador, fecha, hora_ingreso_real, hora_salida_real, tiempo_atraso, estado_asistencia)
            VALUES (%s, %s, NULL, NULL, '00:00:00', 'P')
            """,
            (rut_trabajador, fecha_obj)
        )
        id_asistencia = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO horas_extraordinarias (id_asistencia, cantidad_horas, estado_aprobacion, rut_administrador)
        VALUES (%s, %s, 'A', %s)
        """,
        (id_asistencia, cantidad_horas, rut_admin)
    )

    registrar_auditoria(
        cursor,
        rut_admin,
        f"Autorización Horas Extras ({rut_trabajador})",
        f"Fecha {fecha_obj.strftime('%d/%m/%Y')} | Cantidad: {cantidad_horas} hrs | Asistencia #{id_asistencia}"
    )

    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Horas extraordinarias autorizadas correctamente.", "success")
    return redirect(url_for('horas_extras.listar'))


@horas_extras_bp.route('/resolver/<int:id_he>/<string:decision>')
@solo_admin
def resolver(id_he, decision):
    if decision not in ('A', 'R'):
        return redirect(url_for('horas_extras.listar'))

    rut_admin = session['rut_usuario']
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    pk_he = detectar_pk(cursor, 'horas_extraordinarias') or 'id_horas_extra'
    cursor.execute(f"SELECT * FROM horas_extraordinarias WHERE `{pk_he}` = %s", (id_he,))
    he = cursor.fetchone()

    if he:
        cursor.execute(
            f"UPDATE horas_extraordinarias SET estado_aprobacion = %s, rut_administrador = %s WHERE `{pk_he}` = %s",
            (decision, rut_admin, id_he)
        )
        estado_txt = "Aprobadas" if decision == 'A' else "Rechazadas"
        registrar_auditoria(
            cursor,
            rut_admin,
            f"Horas Extras #{id_he} {estado_txt}",
            f"Asistencia #{he['id_asistencia']} | Cantidad: {he['cantidad_horas']} hrs"
        )
        conexion.commit()
        flash(f"Horas extraordinarias {estado_txt.lower()} correctamente.", "success")

    cursor.close()
    conexion.close()
    return redirect(url_for('horas_extras.listar'))