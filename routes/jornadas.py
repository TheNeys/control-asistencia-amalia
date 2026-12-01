import calendar
import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
import mysql.connector
from db import conectar_db
from decorators import solo_admin
from db_helper import asegurar_columna_fecha_jornada, registrar_auditoria
from routes.asistencia import formatear_hora

jornadas_bp = Blueprint('jornadas', __name__, url_prefix='/jornadas')

MESES_ES = [
    '', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'
]
DIAS_SEMANA_ES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']

@jornadas_bp.route('/')
@solo_admin
def listar():
    hoy = datetime.date.today()
    q = request.args.get('q', '').strip()
    editar_id = request.args.get('editar', '').strip()
    rut_sel = request.args.get('rut', '').strip()

    try:
        anio = int(request.args.get('anio', hoy.year))
        mes = int(request.args.get('mes', hoy.month))
        if mes < 1 or mes > 12:
            mes = hoy.month
    except ValueError:
        anio, mes = hoy.year, hoy.month

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    asegurar_columna_fecha_jornada(cursor)
    conexion.commit()

    # Trabajadores operativos activos (excluye perfil 1 = Administrador)
    cursor.execute("""
        SELECT rut, nombres, apellido_paterno, apellido_materno
        FROM trabajador
        WHERE estado = '1' AND id_perfil != '1'
        ORDER BY apellido_paterno ASC
    """)
    trabajadores = cursor.fetchall()

    if not rut_sel and trabajadores:
        rut_sel = trabajadores[0]['rut']

    # Días ya asignados al trabajador seleccionado en el mes/año visible
    asignados_mes = {}
    if rut_sel:
        cursor.execute("""
            SELECT id_jornada, fecha, hora_ingreso_prog, hora_salida_prog
            FROM jornada_laboral
            WHERE rut_trabajador = %s AND fecha IS NOT NULL AND YEAR(fecha) = %s AND MONTH(fecha) = %s
        """, (rut_sel, anio, mes))
        for fila in cursor.fetchall():
            iso = fila['fecha'].strftime('%Y-%m-%d')
            asignados_mes[iso] = {
                'id_jornada': fila['id_jornada'],
                'horario': f"{formatear_hora(fila['hora_ingreso_prog'])[:5]}-{formatear_hora(fila['hora_salida_prog'])[:5]}"
            }

    # Feriados del mes visible
    cursor.execute("SELECT fecha, descripcion FROM feriados WHERE YEAR(fecha) = %s AND MONTH(fecha) = %s", (anio, mes))
    feriados_mes = {f['fecha'].strftime('%Y-%m-%d'): f['descripcion'] for f in cursor.fetchall()}

    # Matriz del calendario
    semanas_raw = calendar.monthcalendar(anio, mes)
    calendario_semanas = []
    for semana in semanas_raw:
        fila_dias = []
        for idx_dia, num_dia in enumerate(semana):
            if num_dia == 0:
                fila_dias.append(None)
            else:
                fecha_obj = datetime.date(anio, mes, num_dia)
                iso = fecha_obj.strftime('%Y-%m-%d')
                fila_dias.append({
                    'num': num_dia,
                    'iso': iso,
                    'weekday': idx_dia,
                    'es_hoy': (fecha_obj == hoy),
                    'asignado': asignados_mes.get(iso),
                    'feriado': feriados_mes.get(iso)
                })
        calendario_semanas.append(fila_dias)

    prev_mes = 12 if mes == 1 else mes - 1
    prev_anio = anio - 1 if mes == 1 else anio
    next_mes = 1 if mes == 12 else mes + 1
    next_anio = anio + 1 if mes == 12 else anio

    # Consultar jornadas solo de trabajadores operativos y agruparlas por trabajador
    sql = """
        SELECT j.*, t.nombres, t.apellido_paterno, t.apellido_materno
        FROM jornada_laboral j
        INNER JOIN trabajador t ON j.rut_trabajador = t.rut
        WHERE t.id_perfil != '1'
    """
    params = []
    if q:
        sql += " AND (j.rut_trabajador LIKE %s OR t.nombres LIKE %s OR t.apellido_paterno LIKE %s)"
        like_q = f"%{q}%"
        params.extend([like_q, like_q, like_q])

    sql += " ORDER BY t.apellido_paterno ASC, (j.fecha IS NULL) ASC, j.fecha ASC"
    cursor.execute(sql, tuple(params))
    jornadas_raw = cursor.fetchall()

    agrupadas_dict = {}
    for j in jornadas_raw:
        rut_t = j['rut_trabajador']
        if rut_t not in agrupadas_dict:
            agrupadas_dict[rut_t] = {
                'rut': rut_t,
                'nombre_completo': f"{j['nombres']} {j['apellido_paterno']} {j['apellido_materno']}",
                'dias_especificos': 0,
                'tiene_base': False,
                'turnos': []
            }

        ingreso_fmt = formatear_hora(j['hora_ingreso_prog'])[:5]
        salida_fmt = formatear_hora(j['hora_salida_prog'])[:5]

        if j.get('fecha'):
            fecha_fmt = j['fecha'].strftime('%d/%m/%Y')
            dia_semana = DIAS_SEMANA_ES[j['fecha'].weekday()]
            agrupadas_dict[rut_t]['dias_especificos'] += 1
        else:
            fecha_fmt = 'Turno Base General'
            dia_semana = 'Todos los días'
            agrupadas_dict[rut_t]['tiene_base'] = True

        agrupadas_dict[rut_t]['turnos'].append({
            'id_jornada': j['id_jornada'],
            'fecha_fmt': fecha_fmt,
            'dia_semana': dia_semana,
            'es_base': j.get('fecha') is None,
            'ingreso_fmt': ingreso_fmt,
            'salida_fmt': salida_fmt
        })

    resumen_trabajadores = list(agrupadas_dict.values())

    jornada_editar = None
    if editar_id:
        cursor.execute("""
            SELECT j.*, t.nombres, t.apellido_paterno
            FROM jornada_laboral j
            INNER JOIN trabajador t ON j.rut_trabajador = t.rut
            WHERE j.id_jornada = %s
        """, (editar_id,))
        jornada_editar = cursor.fetchone()
        if jornada_editar:
            jornada_editar['ingreso_fmt'] = formatear_hora(jornada_editar['hora_ingreso_prog'])[:5]
            jornada_editar['salida_fmt'] = formatear_hora(jornada_editar['hora_salida_prog'])[:5]

    cursor.close()
    conexion.close()

    return render_template(
        'jornadas.html',
        trabajadores=trabajadores,
        rut_sel=rut_sel,
        anio=anio,
        mes=mes,
        nombre_mes=MESES_ES[mes],
        calendario_semanas=calendario_semanas,
        prev_anio=prev_anio,
        prev_mes=prev_mes,
        next_anio=next_anio,
        next_mes=next_mes,
        resumen_trabajadores=resumen_trabajadores,
        jornada_editar=jornada_editar,
        filtro_q=q
    )

@jornadas_bp.route('/agregar', methods=['POST'])
@solo_admin
def agregar():
    rut_trabajador = request.form.get('rut_trabajador', '').strip()
    fechas_raw = request.form.get('fechas_seleccionadas', '').strip()
    hora_ingreso = request.form.get('hora_ingreso_prog', '').strip()
    hora_salida = request.form.get('hora_salida_prog', '').strip()
    anio = request.form.get('anio', datetime.date.today().year)
    mes = request.form.get('mes', datetime.date.today().month)

    if not rut_trabajador:
        flash("Debes seleccionar un trabajador.", "error")
        return redirect(url_for('jornadas.listar'))

    if not fechas_raw:
        flash("Selecciona al menos un día hábil en el calendario antes de asignar el horario.", "error")
        return redirect(url_for('jornadas.listar', rut=rut_trabajador, anio=anio, mes=mes))

    if hora_salida <= hora_ingreso:
        flash("Error: La hora de salida programada debe ser mayor a la hora de ingreso.", "error")
        return redirect(url_for('jornadas.listar', rut=rut_trabajador, anio=anio, mes=mes))

    fechas = sorted({f.strip() for f in fechas_raw.split(',') if f.strip()})

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)
    asegurar_columna_fecha_jornada(cursor)

    placeholders = ', '.join(['%s'] * len(fechas))
    cursor.execute(
        f"SELECT fecha, descripcion FROM feriados WHERE fecha IN ({placeholders}) ORDER BY fecha ASC",
        tuple(fechas)
    )
    feriados_encontrados = cursor.fetchall()
    if feriados_encontrados:
        detalle = ', '.join(f"{f['fecha'].strftime('%d/%m/%Y')} ({f['descripcion']})" for f in feriados_encontrados)
        cursor.close()
        conexion.close()
        flash(f"Error: No se pueden asignar jornadas laborales en días feriados: {detalle}.", "error")
        return redirect(url_for('jornadas.listar', rut=rut_trabajador, anio=anio, mes=mes))

    for fecha_str in fechas:
        cursor.execute(
            "SELECT id_jornada FROM jornada_laboral WHERE rut_trabajador = %s AND fecha = %s",
            (rut_trabajador, fecha_str)
        )
        existente = cursor.fetchone()
        if existente:
            cursor.execute(
                "UPDATE jornada_laboral SET hora_ingreso_prog = %s, hora_salida_prog = %s WHERE id_jornada = %s",
                (hora_ingreso, hora_salida, existente['id_jornada'])
            )
        else:
            cursor.execute(
                "INSERT INTO jornada_laboral (rut_trabajador, fecha, hora_ingreso_prog, hora_salida_prog) VALUES (%s, %s, %s, %s)",
                (rut_trabajador, fecha_str, hora_ingreso, hora_salida)
            )

    registrar_auditoria(
        cursor,
        session['rut_usuario'],
        f"Asignación Turnos ({rut_trabajador})",
        f"Horario {hora_ingreso}-{hora_salida} en {len(fechas)} día(s): {', '.join(fechas[:5])}"
    )

    conexion.commit()
    cursor.close()
    conexion.close()

    flash(f"Horario {hora_ingreso} - {hora_salida} aplicado correctamente.", "success")
    return redirect(url_for('jornadas.listar', rut=rut_trabajador, anio=anio, mes=mes))

@jornadas_bp.route('/editar/<int:id_jornada>', methods=['POST'])
@solo_admin
def editar(id_jornada):
    fecha = request.form.get('fecha', '').strip() or None
    hora_ingreso = request.form['hora_ingreso_prog'].strip()
    hora_salida = request.form['hora_salida_prog'].strip()

    if hora_salida <= hora_ingreso:
        flash("Error: La hora de salida programada debe ser mayor a la hora de ingreso.", "error")
        return redirect(url_for('jornadas.listar', editar=id_jornada))

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    if fecha:
        cursor.execute("SELECT descripcion FROM feriados WHERE fecha = %s", (fecha,))
        feriado = cursor.fetchone()
        if feriado:
            cursor.close()
            conexion.close()
            flash(f"Error: No se puede mover la jornada al día feriado {fecha} ({feriado['descripcion']}).", "error")
            return redirect(url_for('jornadas.listar', editar=id_jornada))

        cursor.execute("SELECT rut_trabajador FROM jornada_laboral WHERE id_jornada = %s", (id_jornada,))
        actual = cursor.fetchone()
        if actual:
            cursor.execute(
                "SELECT id_jornada FROM jornada_laboral WHERE rut_trabajador = %s AND fecha = %s AND id_jornada != %s",
                (actual['rut_trabajador'], fecha, id_jornada)
            )
            if cursor.fetchone():
                cursor.close()
                conexion.close()
                flash(f"Ese trabajador ya tiene otro turno asignado en la fecha {fecha}.", "error")
                return redirect(url_for('jornadas.listar', editar=id_jornada))

    cursor.execute(
        "UPDATE jornada_laboral SET fecha = %s, hora_ingreso_prog = %s, hora_salida_prog = %s WHERE id_jornada = %s",
        (fecha, hora_ingreso, hora_salida, id_jornada)
    )
    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Jornada laboral actualizada correctamente.", "success")
    return redirect(url_for('jornadas.listar'))

@jornadas_bp.route('/eliminar/<int:id_jornada>')
@solo_admin
def eliminar(id_jornada):
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT rut_trabajador, fecha FROM jornada_laboral WHERE id_jornada = %s", (id_jornada,))
    jornada = cursor.fetchone()
    if jornada:
        if jornada.get('fecha'):
            cursor.execute(
                "SELECT COUNT(*) AS total FROM asistencia WHERE rut_trabajador = %s AND fecha = %s",
                (jornada['rut_trabajador'], jornada['fecha'])
            )
        else:
            cursor.execute(
                "SELECT COUNT(*) AS total FROM asistencia WHERE rut_trabajador = %s",
                (jornada['rut_trabajador'],)
            )

        if cursor.fetchone()['total'] > 0:
            cursor.close()
            conexion.close()
            flash("No se puede eliminar la jornada porque el trabajador ya posee asistencia registrada en esa fecha.", "error")
            return redirect(url_for('jornadas.listar'))

    try:
        cursor.execute("DELETE FROM jornada_laboral WHERE id_jornada = %s", (id_jornada,))
        conexion.commit()
        flash("Jornada laboral eliminada correctamente.", "success")
    except mysql.connector.IntegrityError:
        conexion.rollback()
        flash("No se puede eliminar la jornada por integridad referencial.", "error")
    finally:
        cursor.close()
        conexion.close()

    return redirect(url_for('jornadas.listar'))