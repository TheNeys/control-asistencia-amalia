import datetime
from flask import Blueprint, render_template, request
from db import conectar_db
from decorators import solo_admin
from db_helper import obtener_columnas, detectar_pk, elegir_columna
from routes.asistencia import timedelta_a_time

reportes_bp = Blueprint('reportes', __name__, url_prefix='/reportes')

def contar_dias_habiles(fecha_inicio, fecha_fin, set_feriados):
    if fecha_fin < fecha_inicio:
        return 0
    dias = 0
    actual = fecha_inicio
    while actual <= fecha_fin:
        if actual.weekday() < 5 and actual not in set_feriados:
            dias += 1
        actual += datetime.timedelta(days=1)
    return dias

def _horas_entre(hora_in, hora_out):
    t_in = timedelta_a_time(hora_in)
    t_out = timedelta_a_time(hora_out)
    if not t_in or not t_out:
        return 0.0
    dt_in = datetime.datetime.combine(datetime.date.today(), t_in)
    dt_out = datetime.datetime.combine(datetime.date.today(), t_out)
    if dt_out <= dt_in:
        return 0.0
    return (dt_out - dt_in).total_seconds() / 3600.0

def _primer_valor_texto(fila, candidatos, excluidos):
    for col in candidatos:
        if col and col in fila and fila[col] not in (None, ''):
            return str(fila[col])
    for k, v in fila.items():
        if k not in excluidos and v not in (None, '') and isinstance(v, str):
            return v
    return '-'

@reportes_bp.route('/')
@solo_admin
def resumen():
    hoy = datetime.date.today()
    primer_dia_mes = hoy.replace(day=1)

    desde_str = request.args.get('desde', primer_dia_mes.strftime('%Y-%m-%d')).strip()
    hasta_str = request.args.get('hasta', hoy.strftime('%Y-%m-%d')).strip()

    fecha_desde = datetime.datetime.strptime(desde_str, '%Y-%m-%d').date()
    fecha_hasta = datetime.datetime.strptime(hasta_str, '%Y-%m-%d').date()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    # Días hábiles del período: lunes a viernes descontando feriados
    cursor.execute("SELECT fecha FROM feriados WHERE fecha BETWEEN %s AND %s", (fecha_desde, fecha_hasta))
    set_feriados = {fila['fecha'] for fila in cursor.fetchall()}
    dias_habiles = contar_dias_habiles(fecha_desde, fecha_hasta, set_feriados)

    # Trabajadores operativos (excluye perfil 1 = Administrador)
    cursor.execute("""
        SELECT rut, nombres, apellido_paterno, apellido_materno, id_perfil
        FROM trabajador
        WHERE estado = '1' AND id_perfil != '1'
        ORDER BY apellido_paterno ASC
    """)
    trabajadores = cursor.fetchall()

    reporte_trabajadores = []
    for t in trabajadores:
        rut = t['rut']
        cursor.execute("""
            SELECT * FROM asistencia
            WHERE rut_trabajador = %s AND fecha BETWEEN %s AND %s
        """, (rut, fecha_desde, fecha_hasta))
        asistencias = cursor.fetchall()

        dias_asistidos = sum(1 for a in asistencias if a['estado_asistencia'] in ('P', 'A', 'J'))
        dias_atraso = sum(1 for a in asistencias if a['estado_asistencia'] == 'A')
        dias_justificados = sum(1 for a in asistencias if a['estado_asistencia'] == 'J')
        dias_ausentes = max(0, dias_habiles - dias_asistidos)

        horas_trabajadas = sum(
            _horas_entre(a.get('hora_ingreso_real'), a.get('hora_salida_real'))
            for a in asistencias
        )

        cursor.execute("""
            SELECT COALESCE(SUM(he.cantidad_horas), 0) AS total_extras
            FROM horas_extraordinarias he
            INNER JOIN asistencia a ON he.id_asistencia = a.id_asistencia
            WHERE a.rut_trabajador = %s AND a.fecha BETWEEN %s AND %s AND he.estado_aprobacion = 'A'
        """, (rut, fecha_desde, fecha_hasta))
        extras_aprobadas = float(cursor.fetchone()['total_extras'] or 0)

        horas_totales = round(horas_trabajadas + extras_aprobadas, 1)

        reporte_trabajadores.append({
            'rut': rut,
            'nombre_completo': f"{t['nombres']} {t['apellido_paterno']} {t['apellido_materno']}",
            'dias_habiles': dias_habiles,
            'dias_asistidos': dias_asistidos,
            'dias_ausentes': dias_ausentes,
            'dias_atraso': dias_atraso,
            'dias_justificados': dias_justificados,
            'horas_totales': horas_totales
        })

    # Logs recientes de auditoría administrativa
    pk_aud = detectar_pk(cursor, 'registro_auditoria') or 'id_auditoria'
    cols_aud = obtener_columnas(cursor, 'registro_auditoria')
    col_accion = elegir_columna(cols_aud, ['accion', 'tipo_accion', 'evento', 'actividad', 'operacion'])
    col_detalle = elegir_columna(cols_aud, ['detalle', 'motivo', 'descripcion', 'observacion', 'comentario'])
    col_fecha = elegir_columna(cols_aud, ['fecha_hora', 'fecha', 'fecha_registro', 'creado_en'])

    cursor.execute(f"""
        SELECT r.*, t.nombres, t.apellido_paterno
        FROM registro_auditoria r
        LEFT JOIN trabajador t ON r.rut_administrador = t.rut
        ORDER BY r.`{pk_aud}` DESC
        LIMIT 25
    """)
    auditorias = cursor.fetchall()
    excluidos_texto = {pk_aud, 'rut_administrador', 'nombres', 'apellido_paterno', col_fecha}
    for aud in auditorias:
        aud['id_pk'] = aud.get(pk_aud)
        aud['accion_val'] = _primer_valor_texto(
            aud,
            [col_accion, 'accion', 'tipo_accion', 'evento'],
            excluidos_texto
        )
        aud['detalle_val'] = _primer_valor_texto(
            aud,
            [col_detalle, 'detalle', 'motivo', 'descripcion', 'observacion'],
            excluidos_texto | {'accion_val'}
        )
        aud['fecha_val'] = aud.get(col_fecha, '') if col_fecha else ''

    cursor.close()
    conexion.close()

    return render_template(
        'reportes.html',
        reporte=reporte_trabajadores,
        auditorias=auditorias,
        dias_habiles=dias_habiles,
        feriados_descontados=len(set_feriados),
        filtro_desde=desde_str,
        filtro_hasta=hasta_str
    )