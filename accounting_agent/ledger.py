"""Plano de contas, lancamentos e validacoes contabeis."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

LIMITE_APROVACAO = Decimal("10000.00")


class ErroContabil(Exception):
    """Erro de negocio: o agente deve receber a mensagem e decidir o proximo passo."""


@dataclass
class Lancamento:
    id: int
    data: str
    conta_debito: str
    conta_credito: str
    valor: Decimal
    historico: str
    status: str = "registrado"  # registrado | aguardando_aprovacao | aprovado | rejeitado
    aprovado_por: str | None = None


@dataclass
class Razao:
    plano: dict[str, Any]
    lancamentos: list[Lancamento] = field(default_factory=list)
    _seq: int = 0

    @classmethod
    def carregar(cls, caminho: str | Path) -> "Razao":
        plano = json.loads(Path(caminho).read_text(encoding="utf-8"))
        return cls(plano=plano)

    # ---------- plano de contas ----------
    def _achatar(self, no: dict[str, Any] | None = None, prefixo: str = "") -> dict[str, dict[str, Any]]:
        no = self.plano if no is None else no
        saida: dict[str, dict[str, Any]] = {}
        for codigo, item in no.items():
            chave = codigo if not prefixo else codigo
            saida[chave] = {
                "codigo": codigo,
                "nome": item.get("nome", ""),
                "natureza": item.get("natureza"),
                "aceita_lancamento": bool(item.get("aceita_lancamento", False)),
            }
            if item.get("filhos"):
                saida.update(self._achatar(item["filhos"], prefixo=codigo))
        return saida

    def contas(self) -> dict[str, dict[str, Any]]:
        return self._achatar()

    def buscar_contas(self, termo: str) -> list[dict[str, Any]]:
        termo = (termo or "").strip().lower()
        if not termo:
            return []
        achadas = [
            c for c in self.contas().values()
            if termo in c["nome"].lower() or termo in c["codigo"]
        ]
        achadas.sort(key=lambda c: (not c["aceita_lancamento"], c["codigo"]))
        return achadas[:10]

    def conta(self, codigo: str) -> dict[str, Any]:
        contas = self.contas()
        if codigo not in contas:
            raise ErroContabil(f"Conta '{codigo}' nao existe no plano de contas.")
        conta = contas[codigo]
        if not conta["aceita_lancamento"]:
            raise ErroContabil(
                f"Conta '{codigo} - {conta['nome']}' e sintetica e nao aceita lancamento. "
                "Use uma conta analitica."
            )
        return conta

    # ---------- lancamentos ----------
    def registrar(
        self,
        data_lanc: str,
        conta_debito: str,
        conta_credito: str,
        valor: float | str | Decimal,
        historico: str,
        aprovado_por: str | None = None,
    ) -> Lancamento:
        try:
            data_iso = date.fromisoformat(str(data_lanc)).isoformat()
        except ValueError as exc:
            raise ErroContabil(f"Data invalida: '{data_lanc}'. Use o formato AAAA-MM-DD.") from exc

        try:
            valor_dec = Decimal(str(valor)).quantize(Decimal("0.01"))
        except Exception as exc:  # noqa: BLE001
            raise ErroContabil(f"Valor invalido: '{valor}'.") from exc

        if valor_dec <= 0:
            raise ErroContabil("O valor do lancamento deve ser maior que zero.")
        if not (historico or "").strip():
            raise ErroContabil("Historico e obrigatorio.")
        if conta_debito == conta_credito:
            raise ErroContabil("Conta de debito e conta de credito devem ser diferentes.")

        deb = self.conta(conta_debito)
        cred = self.conta(conta_credito)

        status = "registrado"
        if valor_dec > LIMITE_APROVACAO and not aprovado_por:
            status = "aguardando_aprovacao"

        self._seq += 1
        lanc = Lancamento(
            id=self._seq,
            data=data_iso,
            conta_debito=f"{deb['codigo']} - {deb['nome']}",
            conta_credito=f"{cred['codigo']} - {cred['nome']}",
            valor=valor_dec,
            historico=historico.strip(),
            status=status,
            aprovado_por=aprovado_por,
        )
        self.lancamentos.append(lanc)
        return lanc

    def aprovar(self, lancamento_id: int, aprovador: str) -> Lancamento:
        for lanc in self.lancamentos:
            if lanc.id == lancamento_id:
                if lanc.status != "aguardando_aprovacao":
                    raise ErroContabil(
                        f"Lancamento {lancamento_id} esta com status '{lanc.status}' e nao aguarda aprovacao."
                    )
                lanc.status = "aprovado"
                lanc.aprovado_por = aprovador
                return lanc
        raise ErroContabil(f"Lancamento {lancamento_id} nao encontrado.")

    def pendentes(self) -> list[Lancamento]:
        return [l for l in self.lancamentos if l.status == "aguardando_aprovacao"]

    def efetivados(self) -> list[Lancamento]:
        return [l for l in self.lancamentos if l.status in ("registrado", "aprovado")]

    def saldo(self, codigo: str) -> Decimal:
        conta = self.conta(codigo)
        saldo = Decimal("0.00")
        for lanc in self.efetivados():
            if lanc.conta_debito.startswith(f"{codigo} - "):
                saldo += lanc.valor
            if lanc.conta_credito.startswith(f"{codigo} - "):
                saldo -= lanc.valor
        if conta["natureza"] == "credora":
            saldo = -saldo
        return saldo

    def resumo(self) -> dict[str, Any]:
        total = sum((l.valor for l in self.efetivados()), Decimal("0.00"))
        return {
            "lancamentos_efetivados": len(self.efetivados()),
            "pendentes_de_aprovacao": len(self.pendentes()),
            "valor_total_efetivado": float(total),
            "lancamentos": [
                {
                    "id": l.id,
                    "data": l.data,
                    "debito": l.conta_debito,
                    "credito": l.conta_credito,
                    "valor": float(l.valor),
                    "historico": l.historico,
                    "status": l.status,
                    "aprovado_por": l.aprovado_por,
                }
                for l in self.lancamentos
            ],
        }
