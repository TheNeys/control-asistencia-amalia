CREATE DATABASE IF NOT EXISTS minimarket CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE minimarket;

CREATE TABLE IF NOT EXISTS trabajador (
    rut VARCHAR(12) PRIMARY KEY,
    nombres VARCHAR(50) NOT NULL,
    apellido_paterno VARCHAR(50) NOT NULL,
    apellido_materno VARCHAR(50) NOT NULL,
    correo_electronico VARCHAR(100) NOT NULL UNIQUE,
    contrasena VARCHAR(255) NOT NULL,
    id_perfil CHAR(1) NOT NULL,
    estado CHAR(1) NOT NULL DEFAULT '1',
    template_huella BLOB NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS jornada_laboral (
    id_jornada INT(11) AUTO_INCREMENT PRIMARY KEY,
    rut_trabajador VARCHAR(12) NOT NULL,
    hora_ingreso_prog TIME NOT NULL,
    hora_salida_prog TIME NOT NULL,
    FOREIGN KEY (rut_trabajador) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS asistencia (
    id_asistencia INT(11) AUTO_INCREMENT PRIMARY KEY,
    rut_trabajador VARCHAR(12) NOT NULL,
    fecha DATE NOT NULL,
    hora_ingreso_real TIME NULL,
    hora_salida_real TIME NULL,
    tiempo_atraso TIME NULL,
    estado_asistencia CHAR(1) DEFAULT 'P',
    FOREIGN KEY (rut_trabajador) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS feriados (
    id_feriado INT(11) AUTO_INCREMENT PRIMARY KEY,
    fecha DATE NOT NULL UNIQUE,
    descripcion VARCHAR(50) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS horas_extraordinarias (
    id_hora_extra INT(11) AUTO_INCREMENT PRIMARY KEY,
    id_asistencia INT(11) NOT NULL,
    cantidad_horas DECIMAL(4,2) NOT NULL,
    estado_aprobacion CHAR(1) DEFAULT 'P',
    rut_administrador VARCHAR(12) NULL,
    fecha_aprobacion DATE NULL,
    FOREIGN KEY (id_asistencia) REFERENCES asistencia(id_asistencia) ON DELETE RESTRICT ON UPDATE RESTRICT,
    FOREIGN KEY (rut_administrador) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS incidencia_marcaje (
    id_incidencia INT(11) AUTO_INCREMENT PRIMARY KEY,
    id_asistencia INT(11) NOT NULL,
    tipo CHAR(1) NOT NULL,
    descripcion VARCHAR(255) NULL,
    fecha DATETIME NOT NULL,
    rut_administrador VARCHAR(12) NOT NULL,
    FOREIGN KEY (id_asistencia) REFERENCES asistencia(id_asistencia) ON DELETE RESTRICT ON UPDATE RESTRICT,
    FOREIGN KEY (rut_administrador) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS justificacion (
    id_justificacion INT(11) AUTO_INCREMENT PRIMARY KEY,
    id_asistencia INT(11) NOT NULL,
    fecha_registro DATE NOT NULL,
    tipo CHAR(1) NOT NULL,
    rut_administrador VARCHAR(12) NULL,
    rut_registra VARCHAR(12) NOT NULL,
    fecha_aprobacion DATE NULL,
    motivo VARCHAR(255) NOT NULL,
    archivo VARCHAR(255) NULL,
    estado CHAR(1) DEFAULT 'P',
    FOREIGN KEY (id_asistencia) REFERENCES asistencia(id_asistencia) ON DELETE RESTRICT ON UPDATE RESTRICT,
    FOREIGN KEY (rut_administrador) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT,
    FOREIGN KEY (rut_registra) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS registro_auditoria (
    id_auditoria INT(11) AUTO_INCREMENT PRIMARY KEY,
    rut_administrador VARCHAR(12) NOT NULL,
    accion_realizada VARCHAR(255) NOT NULL,
    fecha_hora DATETIME NOT NULL,
    justificacion VARCHAR(255) NOT NULL,
    FOREIGN KEY (rut_administrador) REFERENCES trabajador(rut) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;