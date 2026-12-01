import datetime
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import conectar_db
from decorators import login_required, es_terminal_autorizado
from db_helper import asegurar_columna_fecha_jornada

asistencia_bp = Blueprint('asistencia', __name__)

def timedelta_a_time(valor):
    if valor is None:
        return None
    if isinstance(valor, datetime.time):
        return valor
    total_seg = int(valor.total_seconds())
    horas = (total_seg // 3600) % 24
    minutos = (total_seg % 3600) // 60
    segundos = total_seg % 60
    return datetime.time(horas, minutos, segundos)

def formatear_hora(valor):
    t = timedelta_a_time(valor)
    return t.strftime('%H:%M:%S') if t else '--:--:--'

def calcular_horas_trabajadas(hora_in, hora_out):
    t_in = timedelta_a_time(hora_in)
    t_out = timedelta_a_time(hora_out)
    if not t_in or not t_out:
        return "00:00:00"
    dt_in = datetime.datetime.combine(datetime.date.today(), t_in)
    dt_out = datetime.datetime.combine(datetime.date.today(), t_out)
    if dt_out <= dt_in:
        return "00:00:00"
    diff = dt_out - dt_in
    seg = int(diff.total_seconds())
    return f"{seg // 3600:02d}:{(seg % 3600) // 60:02d}:{seg % 60:02d}"

def obtener_jornada_fecha(cursor, rut, fecha_obj):
    asegurar_columna_fecha_jornada(cursor)
    cursor.execute(
        """
        SELECT * FROM jornada_laboral
        WHERE rut_trabajador = %s AND (fecha = %s OR fecha IS NULL)
        ORDER BY (fecha IS NULL) ASC, id_jornada DESC
        LIMIT 1
        """,
        (rut, fecha_obj)
    )
    return cursor.fetchone()

@asistencia_bp.route('/asistencia/entrada', methods=['POST'])
@login_required
def registrar_entrada():
    if session.get('id_perfil') != '1' and not es_terminal_autorizado():
        return render_template('errores/403.html'), 403

    rut = session['rut_usuario']
    ahora = datetime.datetime.now()
    hoy = ahora.date()
    hora_actual = ahora.time().replace(microsecond=0)

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    # 1. Bloquear solo si existe una entrada real abierta (con hora_ingreso_real y sin salida)
    cursor.execute(
        """
        SELECT * FROM asistencia
        WHERE rut_trabajador = %s
          AND hora_ingreso_real IS NOT NULL
          AND hora_salida_real IS NULL
        ORDER BY fecha DESC
        LIMIT 1
        """,
        (rut,)
    )
    abierta = cursor.fetchone()
    if abierta:
        if abierta['fecha'] < hoy:
            cursor.execute("UPDATE asistencia SET estado_asistencia = 'I' WHERE id_asistencia = %s", (abierta['id_asistencia'],))
            conexion.commit()
            flash(
                f"Tienes una salida pendiente del día {abierta['fecha'].strftime('%d/%m/%Y')}. "
                "Solicita al administrador regularizar la incidencia antes de marcar una nueva entrada.",
                "error"
            )
        else:
            flash("Ya tienes una entrada abierta hoy. Debes registrar tu salida primero.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('dashboard.portal_trabajador'))

    # 2. Verificar si ya completó su jornada hoy
    cursor.execute(
        """
        SELECT * FROM asistencia
        WHERE rut_trabajador = %s AND fecha = %s AND hora_ingreso_real IS NOT NULL
        LIMIT 1
        """,
        (rut, hoy)
    )
    if cursor.fetchone():
        flash("Ya registraste tu entrada el día de hoy.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('dashboard.portal_trabajador'))

    # 3. Exigir que tenga jornada laboral asignada para hoy
    jornada = obtener_jornada_fecha(cursor, rut, hoy)
    if not jornada:
        cursor.close()
        conexion.close()
        flash("No tienes una jornada laboral asignada para hoy. Solicita al administrador configurar tu turno.", "error")
        return redirect(url_for('dashboard.portal_trabajador'))

    tiempo_atraso_str = "00:00:00"
    estado_asistencia = 'P'

    hora_prog = timedelta_a_time(jornada['hora_ingreso_prog'])
    dt_prog = datetime.datetime.combine(hoy, hora_prog)
    dt_real = datetime.datetime.combine(hoy, hora_actual)
    if dt_real > dt_prog:
        diff_seg = int((dt_real - dt_prog).total_seconds())
        tiempo_atraso_str = f"{diff_seg // 3600:02d}:{(diff_seg % 3600) // 60:02d}:{diff_seg % 60:02d}"
        estado_asistencia = 'A'

    cursor.execute(
        """
        INSERT INTO asistencia (rut_trabajador, fecha, hora_ingreso_real, hora_salida_real, tiempo_atraso, estado_asistencia)
        VALUES (%s, %s, %s, NULL, %s, %s)
        """,
        (rut, hoy, hora_actual.strftime('%H:%M:%S'), tiempo_atraso_str, estado_asistencia)
    )
    conexion.commit()
    cursor.close()
    conexion.close()

    session['confirmacion_marcaje'] = {
        'tipo': 'ENTRADA',
        'hora': hora_actual.strftime('%H:%M:%S'),
        'fecha': hoy.strftime('%d/%m/%Y'),
        'detalle': f"Atraso registrado: {tiempo_atraso_str} (debe justificarse si corresponde)" if estado_asistencia == 'A' else "Ingreso puntual dentro de horario."
    }
    return redirect(url_for('dashboard.portal_trabajador'))

@asistencia_bp.route('/asistencia/salida', methods=['POST'])
@login_required
def registrar_salida():
    if session.get('id_perfil') != '1' and not es_terminal_autorizado():
        return render_template('errores/403.html'), 403

    rut = session['rut_usuario']
    ahora = datetime.datetime.now()
    hoy = ahora.date()
    hora_actual = ahora.time().replace(microsecond=0)

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM asistencia WHERE rut_trabajador = %s AND fecha = %s AND hora_salida_real IS NULL LIMIT 1",
        (rut, hoy)
    )
    asistencia_hoy = cursor.fetchone()

    if not asistencia_hoy or not asistencia_hoy['hora_ingreso_real']:
        flash("No tienes una entrada abierta hoy para registrar salida.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('dashboard.portal_trabajador'))

    hora_entrada = timedelta_a_time(asistencia_hoy['hora_ingreso_real'])

    if hora_actual <= hora_entrada:
        flash("Error de validación: La hora de salida debe ser mayor a la hora de entrada.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('dashboard.portal_trabajador'))

    hora_salida_str = hora_actual.strftime('%H:%M:%S')
    cursor.execute(
        "UPDATE asistencia SET hora_salida_real = %s WHERE id_asistencia = %s",
        (hora_salida_str, asistencia_hoy['id_asistencia'])
    )

    conexion.commit()
    cursor.close()
    conexion.close()

    horas_trabajadas = calcular_horas_trabajadas(hora_entrada, hora_actual)
    session['confirmacion_marcaje'] = {
        'tipo': 'SALIDA',
        'hora': hora_salida_str,
        'fecha': hoy.strftime('%d/%m/%Y'),
        'detalle': f"Total trabajado hoy: {horas_trabajadas}"
    }
    return redirect(url_for('dashboard.portal_trabajador'))

@asistencia_bp.route('/asistencia/salida-sin-entrada', methods=['POST'])
@login_required
def registrar_salida_sin_entrada():
    if session.get('id_perfil') != '1' and not es_terminal_autorizado():
        return render_template('errores/403.html'), 403

    rut = session['rut_usuario']
    ahora = datetime.datetime.now()
    hoy = ahora.date()
    hora_actual = ahora.time().replace(microsecond=0)

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    jornada = obtener_jornada_fecha(cursor, rut, hoy)
    if not jornada:
        cursor.close()
        conexion.close()
        flash("No tienes una jornada laboral asignada para hoy. No puedes registrar marcajes sin turno programado.", "error")
        return redirect(url_for('dashboard.portal_trabajador'))

    cursor.execute("SELECT * FROM asistencia WHERE rut_trabajador = %s AND fecha = %s", (rut, hoy))
    if cursor.fetchone():
        flash("Ya existe un registro de asistencia para hoy.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('dashboard.portal_trabajador'))

    hora_salida_str = hora_actual.strftime('%H:%M:%S')
    cursor.execute(
        """
        INSERT INTO asistencia (rut_trabajador, fecha, hora_ingreso_real, hora_salida_real, tiempo_atraso, estado_asistencia)
        VALUES (%s, %s, NULL, %s, NULL, 'R')
        """,
        (rut, hoy, hora_salida_str)
    )
    conexion.commit()
    cursor.close()
    conexion.close()

    session['confirmacion_marcaje'] = {
        'tipo': 'SALIDA (REVISIÓN POR ENTRADA OMITIDA)',
        'hora': hora_salida_str,
        'fecha': hoy.strftime('%d/%m/%Y'),
        'detalle': "Quedó pendiente de validación administrativa por ingreso no marcado."
    }
    return redirect(url_for('dashboard.portal_trabajador'))

@asistencia_bp.route('/mis-asistencias')
@login_required
def mis_asistencias():
    rut = session['rut_usuario']
    desde = request.args.get('desde', '').strip()
    hasta = request.args.get('hasta', '').strip()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    sql = "SELECT * FROM asistencia WHERE rut_trabajador = %s"
    params = [rut]

    if desde:
        sql += " AND fecha >= %s"
        params.append(desde)
    if hasta:
        sql += " AND fecha <= %s"
        params.append(hasta)

    sql += " ORDER BY fecha DESC, id_asistencia DESC"
    cursor.execute(sql, tuple(params))
    registros = cursor.fetchall()

    for r in registros:
        r['entrada_fmt'] = formatear_hora(r['hora_ingreso_real'])
        r['salida_fmt'] = formatear_hora(r['hora_salida_real'])
        r['atraso_fmt'] = formatear_hora(r['tiempo_atraso']) if r['tiempo_atraso'] else '00:00:00'
        r['trabajado_fmt'] = calcular_horas_trabajadas(r['hora_ingreso_real'], r['hora_salida_real'])

    cursor.close()
    conexion.close()

    return render_template(
        'mis_asistencias.html',
        registros=registros,
        nombre_usuario=session['usuario_logueado'],
        filtro_desde=desde,
        filtro_hasta=hasta
    )

@asistencia_bp.route('/mis-feriados')
@login_required
def mis_feriados():
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT * FROM feriados ORDER BY fecha ASC")
    feriados = cursor.fetchall()
    cursor.close()
    conexion.close()

    return render_template(
        'mis_feriados.html',
        feriados=feriados,
        nombre_usuario=session['usuario_logueado']
    )