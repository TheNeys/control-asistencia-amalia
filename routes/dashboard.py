import datetime
from flask import Blueprint, render_template, session, redirect, url_for
from db import conectar_db
from decorators import solo_admin
from routes.asistencia import formatear_hora, calcular_horas_trabajadas, obtener_jornada_fecha

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/dashboard')
@solo_admin
def panel_admin():
    hoy = datetime.date.today()
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    # Total de trabajadores operativos activos (excluye perfil 1 = Administrador)
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM trabajador
        WHERE estado = '1' AND id_perfil != '1'
    """)
    total_activos = cursor.fetchone()['total']

    # Presentes en este momento: tienen entrada hoy y aún no han marcado salida
    cursor.execute("""
        SELECT COUNT(DISTINCT a.rut_trabajador) AS presentes
        FROM asistencia a
        INNER JOIN trabajador t ON a.rut_trabajador = t.rut
        WHERE a.fecha = %s
          AND t.estado = '1'
          AND t.id_perfil != '1'
          AND a.hora_ingreso_real IS NOT NULL
          AND a.hora_salida_real IS NULL
    """, (hoy,))
    presentes = cursor.fetchone()['presentes']

    # Con atraso hoy
    cursor.execute("""
        SELECT COUNT(DISTINCT a.rut_trabajador) AS atrasos
        FROM asistencia a
        INNER JOIN trabajador t ON a.rut_trabajador = t.rut
        WHERE a.fecha = %s
          AND t.estado = '1'
          AND t.id_perfil != '1'
          AND a.estado_asistencia = 'A'
    """, (hoy,))
    atrasos = cursor.fetchone()['atrasos']

    # Trabajadores operativos activos que aún no registran entrada hoy
    cursor.execute("""
        SELECT COUNT(*) AS ausentes
        FROM trabajador t
        WHERE t.estado = '1'
          AND t.id_perfil != '1'
          AND t.rut NOT IN (
              SELECT DISTINCT rut_trabajador
              FROM asistencia
              WHERE fecha = %s AND hora_ingreso_real IS NOT NULL
          )
    """, (hoy,))
    ausentes = cursor.fetchone()['ausentes']

    cursor.close()
    conexion.close()

    return render_template(
        'dashboard.html',
        nombre_usuario=session.get('usuario_logueado', 'Administrador'),
        presentes=presentes,
        total_activos=total_activos,
        ausentes=ausentes,
        atrasos=atrasos
    )

@dashboard_bp.route('/portal-trabajador')
def portal_trabajador():
    if 'rut_usuario' not in session:
        return redirect(url_for('auth.inicio'))

    confirmacion = session.pop('confirmacion_marcaje', None)
    rut = session['rut_usuario']
    hoy = datetime.date.today()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    # Solo bloquear si existe una entrada real abierta (con hora de ingreso y sin salida) de un día anterior
    cursor.execute("""
        SELECT * FROM asistencia
        WHERE rut_trabajador = %s
          AND hora_ingreso_real IS NOT NULL
          AND hora_salida_real IS NULL
          AND fecha < %s
        ORDER BY fecha DESC, id_asistencia DESC
        LIMIT 1
    """, (rut, hoy))
    pendiente_anterior = cursor.fetchone()

    estado_marcaje = 'SIN_ENTRADA'
    asistencia_info = None

    if pendiente_anterior:
        estado_marcaje = 'BLOQUEADO_PENDIENTE'
        asistencia_info = {
            'fecha_fmt': pendiente_anterior['fecha'].strftime('%d/%m/%Y'),
            'entrada_fmt': formatear_hora(pendiente_anterior['hora_ingreso_real'])
        }
    else:
        cursor.execute("""
            SELECT * FROM asistencia
            WHERE rut_trabajador = %s AND fecha = %s
            ORDER BY id_asistencia DESC
            LIMIT 1
        """, (rut, hoy))
        asist_hoy = cursor.fetchone()

        if asist_hoy:
            if asist_hoy['hora_ingreso_real'] is not None and asist_hoy['hora_salida_real'] is None:
                estado_marcaje = 'ENTRADA_ABIERTA'
                asistencia_info = {
                    'entrada_fmt': formatear_hora(asist_hoy['hora_ingreso_real']),
                    'atraso_fmt': formatear_hora(asist_hoy['tiempo_atraso']) if asist_hoy['tiempo_atraso'] else '00:00:00',
                    'estado_asistencia': asist_hoy['estado_asistencia']
                }
            elif asist_hoy['hora_ingreso_real'] is not None and asist_hoy['hora_salida_real'] is not None:
                estado_marcaje = 'JORNADA_COMPLETADA'
                asistencia_info = {
                    'entrada_fmt': formatear_hora(asist_hoy['hora_ingreso_real']),
                    'salida_fmt': formatear_hora(asist_hoy['hora_salida_real']),
                    'atraso_fmt': formatear_hora(asist_hoy['tiempo_atraso']) if asist_hoy['tiempo_atraso'] else '00:00:00',
                    'trabajado_fmt': calcular_horas_trabajadas(asist_hoy['hora_ingreso_real'], asist_hoy['hora_salida_real'])
                }
            else:
                jornada_hoy = obtener_jornada_fecha(cursor, rut, hoy)
                if not jornada_hoy:
                    estado_marcaje = 'SIN_JORNADA_HOY'
                else:
                    asistencia_info = {
                        'turno_hoy': f"{formatear_hora(jornada_hoy['hora_ingreso_prog'])[:5]} - {formatear_hora(jornada_hoy['hora_salida_prog'])[:5]}"
                    }
        else:
            jornada_hoy = obtener_jornada_fecha(cursor, rut, hoy)
            if not jornada_hoy:
                estado_marcaje = 'SIN_JORNADA_HOY'
                cursor.execute("""
                    SELECT fecha, hora_ingreso_prog, hora_salida_prog
                    FROM jornada_laboral
                    WHERE rut_trabajador = %s AND fecha > %s
                    ORDER BY fecha ASC
                    LIMIT 1
                """, (rut, hoy))
                proximo = cursor.fetchone()
                if proximo:
                    asistencia_info = {
                        'proximo_turno': f"{proximo['fecha'].strftime('%d/%m/%Y')} ({formatear_hora(proximo['hora_ingreso_prog'])[:5]} - {formatear_hora(proximo['hora_salida_prog'])[:5]})"
                    }
            else:
                asistencia_info = {
                    'turno_hoy': f"{formatear_hora(jornada_hoy['hora_ingreso_prog'])[:5]} - {formatear_hora(jornada_hoy['hora_salida_prog'])[:5]}"
                }

    cursor.close()
    conexion.close()

    return render_template(
        'portal_trabajador.html',
        nombre_usuario=session.get('usuario_logueado', 'Trabajador'),
        estado_marcaje=estado_marcaje,
        asistencia_info=asistencia_info,
        confirmacion=confirmacion
    )