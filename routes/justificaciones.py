import datetime
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import conectar_db
from decorators import login_required, solo_admin
from db_helper import obtener_columnas, detectar_pk, elegir_columna, registrar_auditoria

justificaciones_bp = Blueprint('justificaciones', __name__)

@justificaciones_bp.route('/justificaciones')
@solo_admin
def listar_admin():
    q = request.args.get('q', '').strip()
    estado = request.args.get('estado', '').strip()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    pk_just = detectar_pk(cursor, 'justificacion') or 'id_justificacion'
    cols_just = obtener_columnas(cursor, 'justificacion')
    col_motivo = elegir_columna(cols_just, ['motivo', 'descripcion', 'detalle', 'observacion'])
    col_estado = elegir_columna(cols_just, ['estado_aprobacion', 'estado_justificacion', 'estado'])

    sql = f"""
        SELECT j.*, a.fecha AS fecha_asistencia, a.estado_asistencia, a.rut_trabajador,
               t.nombres, t.apellido_paterno
        FROM justificacion j
        INNER JOIN asistencia a ON j.id_asistencia = a.id_asistencia
        INNER JOIN trabajador t ON a.rut_trabajador = t.rut
        WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (a.rut_trabajador LIKE %s OR t.nombres LIKE %s OR t.apellido_paterno LIKE %s)"
        like_q = f"%{q}%"
        params.extend([like_q, like_q, like_q])
    if estado and col_estado:
        sql += f" AND j.`{col_estado}` = %s"
        params.append(estado)

    sql += f" ORDER BY j.`{pk_just}` DESC"
    cursor.execute(sql, tuple(params))
    lista = cursor.fetchall()

    for item in lista:
        item['id_pk'] = item.get(pk_just)
        item['motivo_val'] = item.get(col_motivo, '') if col_motivo else ''
        item['estado_val'] = str(item.get(col_estado, 'P')) if col_estado else 'P'

    cursor.close()
    conexion.close()

    return render_template(
        'justificaciones.html',
        justificaciones=lista,
        filtro_q=q,
        filtro_estado=estado
    )

@justificaciones_bp.route('/justificaciones/crear', methods=['POST'])
@login_required
def crear():
    id_asistencia = request.form['id_asistencia']
    motivo = request.form['motivo'].strip()
    rut_actual = session['rut_usuario']
    es_admin = session.get('id_perfil') == '1'

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT * FROM asistencia WHERE id_asistencia = %s", (id_asistencia,))
    asist = cursor.fetchone()
    if not asist:
        cursor.close()
        conexion.close()
        flash("Registro de asistencia no válido.", "error")
        return redirect(url_for('justificaciones.listar_admin' if es_admin else 'justificaciones.mis_justificaciones'))

    cursor.execute("SELECT * FROM justificacion WHERE id_asistencia = %s", (id_asistencia,))
    if cursor.fetchone():
        cursor.close()
        conexion.close()
        flash("Ya existe una justificación asociada a ese registro.", "error")
        return redirect(url_for('justificaciones.listar_admin' if es_admin else 'justificaciones.mis_justificaciones'))

    cols_just = obtener_columnas(cursor, 'justificacion')
    datos = {
        'id_asistencia': id_asistencia,
        'rut_registra': rut_actual
    }
    if es_admin and 'rut_administrador' in cols_just:
        datos['rut_administrador'] = rut_actual

    col_motivo = elegir_columna(cols_just, ['motivo', 'descripcion', 'detalle', 'observacion'])
    if col_motivo:
        datos[col_motivo] = motivo

    col_estado = elegir_columna(cols_just, ['estado_aprobacion', 'estado_justificacion', 'estado'])
    if col_estado:
        datos[col_estado] = 'A' if es_admin else 'P'

    col_fecha = elegir_columna(cols_just, ['fecha_registro', 'fecha_solicitud', 'fecha'])
    if col_fecha:
        datos[col_fecha] = datetime.date.today().strftime('%Y-%m-%d')

    campos = ', '.join(f"`{k}`" for k in datos.keys())
    placeholders = ', '.join(['%s'] * len(datos))
    cursor.execute(f"INSERT INTO justificacion ({campos}) VALUES ({placeholders})", tuple(datos.values()))

    if es_admin:
        cursor.execute("UPDATE asistencia SET estado_asistencia = 'J' WHERE id_asistencia = %s", (id_asistencia,))
        registrar_auditoria(
            cursor,
            rut_actual,
            f"Justificación Aprobada (Asistencia #{id_asistencia})",
            f"Trabajador {asist['rut_trabajador']} | Motivo: {motivo}"
        )

    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Justificación registrada correctamente.", "success")
    return redirect(url_for('justificaciones.listar_admin' if es_admin else 'justificaciones.mis_justificaciones'))

@justificaciones_bp.route('/justificaciones/resolver/<int:id_just>/<string:decision>')
@solo_admin
def resolver(id_just, decision):
    if decision not in ('A', 'R'):
        return redirect(url_for('justificaciones.listar_admin'))

    rut_admin = session['rut_usuario']
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    pk_just = detectar_pk(cursor, 'justificacion') or 'id_justificacion'
    cols_just = obtener_columnas(cursor, 'justificacion')
    col_estado = elegir_columna(cols_just, ['estado_aprobacion', 'estado_justificacion', 'estado'])

    cursor.execute(f"SELECT * FROM justificacion WHERE `{pk_just}` = %s", (id_just,))
    just = cursor.fetchone()
    if just and col_estado:
        if 'rut_administrador' in cols_just:
            cursor.execute(
                f"UPDATE justificacion SET `{col_estado}` = %s, rut_administrador = %s WHERE `{pk_just}` = %s",
                (decision, rut_admin, id_just)
            )
        else:
            cursor.execute(
                f"UPDATE justificacion SET `{col_estado}` = %s WHERE `{pk_just}` = %s",
                (decision, id_just)
            )

        if decision == 'A':
            cursor.execute("UPDATE asistencia SET estado_asistencia = 'J' WHERE id_asistencia = %s", (just['id_asistencia'],))

        estado_txt = "Aprobada" if decision == 'A' else "Rechazada"
        registrar_auditoria(
            cursor,
            rut_admin,
            f"Justificación #{id_just} {estado_txt}",
            f"Asociada a Asistencia #{just['id_asistencia']}"
        )
        conexion.commit()
        flash(f"Justificación {estado_txt.lower()}.", "success")

    cursor.close()
    conexion.close()
    return redirect(url_for('justificaciones.listar_admin'))

@justificaciones_bp.route('/mis-justificaciones')
@login_required
def mis_justificaciones():
    rut = session['rut_usuario']
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    pk_just = detectar_pk(cursor, 'justificacion') or 'id_justificacion'
    cols_just = obtener_columnas(cursor, 'justificacion')
    col_motivo = elegir_columna(cols_just, ['motivo', 'descripcion', 'detalle', 'observacion'])
    col_estado = elegir_columna(cols_just, ['estado_aprobacion', 'estado_justificacion', 'estado'])

    cursor.execute(f"""
        SELECT j.*, a.fecha AS fecha_asistencia, a.estado_asistencia
        FROM justificacion j
        INNER JOIN asistencia a ON j.id_asistencia = a.id_asistencia
        WHERE a.rut_trabajador = %s
        ORDER BY j.`{pk_just}` DESC
    """, (rut,))
    mis_list = cursor.fetchall()
    for m in mis_list:
        m['motivo_val'] = m.get(col_motivo, '') if col_motivo else ''
        m['estado_val'] = str(m.get(col_estado, 'P')) if col_estado else 'P'

    cursor.execute("""
        SELECT id_asistencia, fecha, estado_asistencia
        FROM asistencia
        WHERE rut_trabajador = %s AND estado_asistencia IN ('A', 'F', 'I', 'R')
        ORDER BY fecha DESC
    """, (rut,))
    eventos = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template(
        'mis_justificaciones.html',
        justificaciones=mis_list,
        eventos=eventos,
        nombre_usuario=session['usuario_logueado']
    )