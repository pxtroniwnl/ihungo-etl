"""Carga de configuración (config.yaml, familias.yaml) y variables de entorno (.env)."""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .normalizar import texto

RAIZ_PIPELINE = Path(__file__).resolve().parents[2]  # pipelines/historical: config/, sql/, logs/
RAIZ_REPO = RAIZ_PIPELINE.parents[1]                  # repo root: .env and the database (sql/, model/, governance/)


def cargar_env(ruta: Path | None = None):
    """Lee un archivo .env simple (CLAVE=valor) sin pisar variables ya definidas."""
    ruta = ruta or RAIZ_REPO / ".env"
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Familia:
    id: str
    descripcion: str
    raices: list
    rutas: list
    excluir: list
    hoja: str
    requeridas: list
    tabla_raw: str
    sistema_origen: str
    destino: list

    def aplica_a_ruta(self, raiz: str, ruta_rel_norm: str) -> bool:
        if raiz not in self.raices:
            return False
        if not any(re.search(p, ruta_rel_norm) for p in self.rutas):
            return False
        return not any(re.search(p, ruta_rel_norm) for p in self.excluir)

    def aplica_a_hoja(self, nombre_hoja: str) -> bool:
        return re.search(self.hoja, texto(nombre_hoja)) is not None


@dataclass
class Config:
    version_etl: str
    version_modelo: str
    raices: dict
    extensiones: list
    excluir_global: list
    precedencia: list
    calidad: dict
    lectura: dict
    familias: list = field(default_factory=list)

    def excluido(self, ruta_rel_norm: str) -> bool:
        return any(re.search(p, ruta_rel_norm) for p in self.excluir_global)

    def precedencia_de(self, ruta_rel_norm: str):
        for r in self.precedencia:
            if re.search(r["patron"], ruta_rel_norm):
                return r["prioridad"], r["version"]
        return 0, "BASE"


def cargar(dir_config: Path | None = None, raices_override: dict | None = None) -> Config:
    d = dir_config or RAIZ_PIPELINE / "config"
    g = yaml.safe_load((d / "config.yaml").read_text(encoding="utf-8"))
    f = yaml.safe_load((d / "familias.yaml").read_text(encoding="utf-8"))
    cfg = Config(
        version_etl=g["version_etl"], version_modelo=g["version_modelo"],
        raices=dict(g["raices"]), extensiones=[e.lower() for e in g["extensiones"]],
        excluir_global=g["excluir_global"], precedencia=g["precedencia"],
        calidad=g["calidad"], lectura=g["lectura"],
    )
    if raices_override:
        cfg.raices.update({k: v for k, v in raices_override.items() if v})
    for x in f["familias"]:
        r = x["raiz"]
        cfg.familias.append(Familia(
            id=x["id"], descripcion=x.get("descripcion", ""),
            raices=r if isinstance(r, list) else [r], rutas=x.get("rutas", [".*"]),
            excluir=x.get("excluir", []), hoja=x.get("hoja", ".*"),
            requeridas=x["requeridas"], tabla_raw=x["tabla_raw"],
            sistema_origen=x["sistema_origen"], destino=x.get("destino", []),
        ))
    return cfg
