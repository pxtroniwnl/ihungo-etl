"""Calendario de Colombia: festivos (Ley 51 de 1983, «ley Emiliani») y quincena de corte de Olímpica (26-10 y 11-25)."""
import datetime as dt

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
DIAS = ["LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO"]


def pascua(anio):
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(anio, mes, dia)


def al_lunes(d):
    return d + dt.timedelta(days=(7 - d.weekday()) % 7)


def festivos(anio):
    fijos = [(1, 1), (5, 1), (7, 20), (8, 7), (12, 8), (12, 25)]
    emiliani = [(1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11)]
    p = pascua(anio)
    s = {dt.date(anio, m, d) for m, d in fijos}
    s |= {al_lunes(dt.date(anio, m, d)) for m, d in emiliani}
    s |= {p - dt.timedelta(days=3), p - dt.timedelta(days=2)}               # jueves y viernes santo
    s |= {al_lunes(p + dt.timedelta(days=n)) for n in (39, 60, 68)}         # Ascensión, Corpus, Sagrado Corazón
    return s


def quincena(d):
    """Quincena de corte: del 26 al 10 es Q1 del mes que termina el 10; del 11 al 25 es Q2."""
    if d.day >= 26:
        sig = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        ini, fin, etiqueta = d.replace(day=26), sig.replace(day=10), f"{sig.year}-{sig.month:02d} Q1"
    elif d.day <= 10:
        ant = d.replace(day=1) - dt.timedelta(days=1)
        ini, fin, etiqueta = ant.replace(day=26), d.replace(day=10), f"{d.year}-{d.month:02d} Q1"
    else:
        ini, fin, etiqueta = d.replace(day=11), d.replace(day=25), f"{d.year}-{d.month:02d} Q2"
    return etiqueta, ini, fin


def filas(desde=dt.date(2023, 1, 1), hasta=dt.date(2027, 12, 31)):
    fest = set()
    for a in range(desde.year, hasta.year + 1):
        fest |= festivos(a)
    d = desde
    while d <= hasta:
        q, qi, qf = quincena(d)
        es_f = d in fest
        tipo = "FESTIVO" if es_f else ("DOMINICAL" if d.weekday() == 6 else "ORDINARIO")
        yield (int(d.strftime("%Y%m%d")), d, d.year, d.month, DIAS[d.weekday()], d.isocalendar()[1], q, qi, qf, tipo, es_f)
        d += dt.timedelta(days=1)
