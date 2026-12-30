"""Trilha de evidencia: cada volta do loop vira uma linha JSON (JSONL)."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class Trilha:
    caminho: Path
    eventos: list[dict[str, Any]] = field(default_factory=list)
    inicio: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.caminho.write_text("", encoding="utf-8")

    def registrar(self, tipo: str, **dados: Any) -> dict[str, Any]:
        evento = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "tipo": tipo,
            **dados,
        }
        self.eventos.append(evento)
        with self.caminho.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(evento, ensure_ascii=False) + "\n")
        return evento

    def encerrar(self, resultado: dict[str, Any]) -> None:
        self.registrar(
            "fim",
            duracao_s=round(time.time() - self.inicio, 3),
            resultado=resultado,
            total_eventos=len(self.eventos),
        )


def hash_conteudo(texto: str) -> str:
    import hashlib

    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]
