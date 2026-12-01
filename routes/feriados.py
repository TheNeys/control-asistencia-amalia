from flask import Blueprint, render_template, request, redirect, url_for, flash
import mysql.connector
from db import conectar_db
from decorators import solo_admin

feriados_bp = Blueprint('feriados', __name__, url_prefix='/feriados')

@feriados_bp.route('/')
@solo_admin
def listar():
    q = request.args.get('q', '').strip()
    anio = request.args.get('anio', '').strip()
    editar_id = request.args.get('editar', '').strip()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    sql = "SELECT * FROM feriados WHERE 1=1"
    params = []
    if q:
        sql += " AND descripcion LIKE %s"
        params.append(f"%{q}%")
    if anio:
        sql += " AND YEAR(fecha) = %s"
        params.append(anio)

    sql += " ORDER BY fecha ASC"
    cursor.execute(sql, tuple(params))
    feriados = cursor.fetchall()

    feriado_editar = None
    if editar_id:
        cursor.execute("SELECT * FROM feriados WHERE id_feriado = %s", (editar_id,))
        feriado_editar = cursor.fetchone()

    cursor.close()
    conexion.close()

    return render_template(
        'feriados.html',
        feriados=feriados,
        feriado_editar=feriado_editar,
        filtro_q=q,
        filtro_anio=anio
    )

@feriados_bp.route('/agregar', methods=['POST'])
@solo_admin
def agregar():
    fecha = request.form['fecha'].strip()
    descripcion = request.form['descripcion'].strip()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT id_feriado FROM feriados WHERE fecha = %s", (fecha,))
    if cursor.fetchone():
        flash(f"Error: La fecha {fecha} ya se encuentra registrada como feriado.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('feriados.listar'))

    cursor.execute("INSERT INTO feriados (fecha, descripcion) VALUES (%s, %s)", (fecha, descripcion))
    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Día feriado registrado correctamente.", "success")
    return redirect(url_for('feriados.listar'))

@feriados_bp.route('/editar/<int:id_feriado>', methods=['POST'])
@solo_admin
def editar(id_feriado):
    fecha = request.form['fecha'].strip()
    descripcion = request.form['descripcion'].strip()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT id_feriado FROM feriados WHERE fecha = %s AND id_feriado != %s", (fecha, id_feriado))
    if cursor.fetchone():
        flash(f"Error: Ya existe otro feriado registrado en la fecha {fecha}.", "error")
        cursor.close()
        conexion.close()
        return redirect(url_for('feriados.listar', editar=id_feriado))

    cursor.execute(
        "UPDATE feriados SET fecha = %s, descripcion = %s WHERE id_feriado = %s",
        (fecha, descripcion, id_feriado)
    )
    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Feriado actualizado correctamente.", "success")
    return redirect(url_for('feriados.listar'))

@feriados_bp.route('/eliminar/<int:id_feriado>')
@solo_admin
def eliminar(id_feriado):
    conexion = conectar_db()
    cursor = conexion.cursor()
    try:
        cursor.execute("DELETE FROM feriados WHERE id_feriado = %s", (id_feriado,))
        conexion.commit()
        flash("Feriado eliminado correctamente.", "success")
    except mysql.connector.IntegrityError:
        conexion.rollback()
        flash("No se puede eliminar el feriado por integridad referencial.", "error")
    finally:
        cursor.close()
        conexion.close()

    return redirect(url_for('feriados.listar'))