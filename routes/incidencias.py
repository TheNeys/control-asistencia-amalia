import datetime
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import conectar_db
from decorators import solo_admin
from db_helper import obtener_columnas, detectar_pk, elegir_columna, registrar_auditoria
from routes.asistencia import formatear_hora, timedelta_a_time

incidencias_bp = Blueprint('incidencias', __name__, url_prefix='/incidencias')

@incidencias_bp.route('/')
@solo_admin
def listar():
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    # Solo salidas pendientes de regularización (entrada registrada y salida pendiente)
    cursor.execute("""
        SELECT a.*, t.nombres, t.apellido_paterno, t.apellido_materno
        FROM asistencia a
        INNER JOIN trabajador t ON a.rut_trabajador = t.rut
        WHERE a.hora_ingreso_real IS NOT NULL AND a.hora_salida_real IS NULL
        ORDER BY a.fecha DESC, a.id_asistencia DESC
    """)
    pendientes = cursor.fetchall()
    for p in pendientes:
        p['entrada_fmt'] = formatear_hora(p['hora_ingreso_real'])[:5] if p['hora_ingreso_real'] else None
        p['salida_fmt'] = None

    pk_inc = detectar_pk(cursor, 'incidencia_marcaje') or 'id_incidencia'
    cursor.execute(f"""
        SELECT i.*, a.fecha AS fecha_asistencia, a.rut_trabajador,
               t.nombres, t.apellido_paterno,
               adm.nombres AS admin_nombre, adm.apellido_paterno AS admin_apellido
        FROM incidencia_marcaje i
        INNER JOIN asistencia a ON i.id_asistencia = a.id_asistencia
        INNER JOIN trabajador t ON a.rut_trabajador = t.rut
        LEFT JOIN trabajador adm ON i.rut_administrador = adm.rut
        ORDER BY i.`{pk_inc}` DESC
    """)
    historial = cursor.fetchall()

    cols_inc = obtener_columnas(cursor, 'incidencia_marcaje')
    col_tipo = elegir_columna(cols_inc, ['tipo_incidencia', 'tipo', 'codigo_tipo'])
    col_motivo = elegir_columna(cols_inc, ['motivo', 'observacion', 'descripcion', 'detalle'])

    for h in historial:
        h['id_pk'] = h.get(pk_inc)
        h['tipo_val'] = h.get(col_tipo, '') if col_tipo else ''
        h['motivo_val'] = h.get(col_motivo, '') if col_motivo else ''

    cursor.close()
    conexion.close()

    return render_template('incidencias.html', pendientes=pendientes, historial=historial)

@incidencias_bp.route('/regularizar/<int:id_asistencia>', methods=['POST'])
@solo_admin
def regularizar(id_asistencia):
    hora_manual = request.form['hora_manual'].strip()
    motivo = request.form['motivo'].strip()
    rut_admin = session['rut_usuario']

    if not motivo:
        flash("Debes ingresar un motivo obligatorio para la regularización y auditoría.", "error")
        return redirect(url_for('incidencias.listar'))

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT * FROM asistencia WHERE id_asistencia = %s", (id_asistencia,))
    asist = cursor.fetchone()
    if not asist:
        cursor.close()
        conexion.close()
        flash("El registro de asistencia no existe.", "error")
        return redirect(url_for('incidencias.listar'))

    if asist['hora_salida_real'] is not None or asist['hora_ingreso_real'] is None:
        cursor.close()
        conexion.close()
        flash("Solo se pueden regularizar salidas pendientes de registros con entrada marcada.", "error")
        return redirect(url_for('incidencias.listar'))

    h_manual_time = datetime.datetime.strptime(hora_manual, '%H:%M').time()
    h_entrada = timedelta_a_time(asist['hora_ingreso_real'])
    if h_manual_time <= h_entrada:
        cursor.close()
        conexion.close()
        flash("Error: La hora de salida regularizada debe ser mayor a la hora de entrada.", "error")
        return redirect(url_for('incidencias.listar'))

    nuevo_estado = 'A' if asist['tiempo_atraso'] and str(asist['tiempo_atraso']) not in ('0:00:00', '00:00:00') else 'P'
    cursor.execute(
        "UPDATE asistencia SET hora_salida_real = %s, estado_asistencia = %s WHERE id_asistencia = %s",
        (h_manual_time.strftime('%H:%M:%S'), nuevo_estado, id_asistencia)
    )

    cols_inc = obtener_columnas(cursor, 'incidencia_marcaje')
    datos_inc = {
        'id_asistencia': id_asistencia,
        'rut_administrador': rut_admin
    }
    col_tipo = elegir_columna(cols_inc, ['tipo_incidencia', 'tipo', 'codigo_tipo'])
    if col_tipo:
        datos_inc[col_tipo] = 'S'
    col_motivo = elegir_columna(cols_inc, ['motivo', 'observacion', 'descripcion', 'detalle'])
    if col_motivo:
        datos_inc[col_motivo] = motivo
    col_fecha = elegir_columna(cols_inc, ['fecha_registro', 'fecha_hora', 'fecha'])
    if col_fecha:
        datos_inc[col_fecha] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    campos = ', '.join(f"`{k}`" for k in datos_inc.keys())
    placeholders = ', '.join(['%s'] * len(datos_inc))
    cursor.execute(f"INSERT INTO incidencia_marcaje ({campos}) VALUES ({placeholders})", tuple(datos_inc.values()))

    registrar_auditoria(
        cursor,
        rut_admin,
        f"Regularización Olvido Salida (Asistencia #{id_asistencia})",
        f"Trabajador {asist['rut_trabajador']} | Salida fijada: {hora_manual} | Motivo: {motivo}"
    )

    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Salida regularizada y registrada en auditoría correctamente.", "success")
    return redirect(url_for('incidencias.listar'))