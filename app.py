import os
from flask import Flask, render_template, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clave-local-para-pruebas")


def evaluar_estudiante(nombre, medio, fin, asistencia, recuperacion=None):
    """Aplica las mismas condiciones del algoritmo del cuaderno de Colab."""
    if asistencia < 75:
        return {
            "promedio": round((medio + fin) / 2, 2),
            "resultado": "Reprueba por faltas",
            "recuperacion": "—",
        }

    promedio = (medio + fin) / 2

    if promedio < 4:
        return {
            "promedio": round(promedio, 2),
            "resultado": "Reprueba por notas",
            "recuperacion": "—",
        }

    if promedio >= 7:
        return {
            "promedio": round(promedio, 2),
            "resultado": "Aprueba",
            "recuperacion": "—",
        }

    if recuperacion is None:
        return {
            "promedio": round(promedio, 2),
            "resultado": "Debe dar recuperación",
            "recuperacion": "Pendiente",
        }

    promedio_recuperacion = (promedio + recuperacion) / 2
    return {
        "promedio": round(promedio, 2),
        "resultado": (
            "Aprueba con recuperación"
            if promedio_recuperacion >= 7
            else "Reprueba por notas con recuperación"
        ),
        "recuperacion": round(promedio_recuperacion, 2),
    }


@app.route("/", methods=["GET", "POST"])
def index():
    estudiantes = session.get("estudiantes", [])
    error = None

    if request.method == "POST":
        accion = request.form.get("accion", "agregar")

        if accion == "limpiar":
            session["estudiantes"] = []
            return redirect(url_for("index"))

        try:
            nombre = request.form.get("nombre", "").strip()
            medio = float(request.form.get("medio", ""))
            fin = float(request.form.get("fin", ""))
            asistencia = float(request.form.get("asistencia", ""))
            recuperacion_texto = request.form.get("recuperacion", "").strip()

            if not nombre:
                raise ValueError("Ingrese el nombre del estudiante.")
            if not (0 <= medio <= 10 and 0 <= fin <= 10):
                raise ValueError("Las notas de medio y fin de ciclo deben estar entre 0 y 10.")
            if not (0 <= asistencia <= 100):
                raise ValueError("La asistencia debe estar entre 0 y 100.")

            promedio = (medio + fin) / 2
            necesita_recuperacion = asistencia >= 75 and 4 <= promedio < 7

            recuperacion = None
            if necesita_recuperacion:
                if recuperacion_texto == "":
                    raise ValueError("Este estudiante necesita una nota de recuperación.")
                recuperacion = float(recuperacion_texto)
                if not 0 <= recuperacion <= 10:
                    raise ValueError("La nota de recuperación debe estar entre 0 y 10.")

            evaluacion = evaluar_estudiante(
                nombre, medio, fin, asistencia, recuperacion
            )

            estudiante = {
                "nombre": nombre,
                "medio": medio,
                "fin": fin,
                "asistencia": asistencia,
                **evaluacion,
            }
            estudiantes.append(estudiante)
            session["estudiantes"] = estudiantes
            return redirect(url_for("index"))

        except ValueError as exc:
            error = str(exc)

    total = len(estudiantes)
    aprobados = sum(
        1 for e in estudiantes
        if e["resultado"].startswith("Aprueba")
    )
    reprobados = total - aprobados

    return render_template(
        "index.html",
        estudiantes=estudiantes,
        total=total,
        aprobados=aprobados,
        reprobados=reprobados,
        error=error,
    )


if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=puerto, debug=False)
