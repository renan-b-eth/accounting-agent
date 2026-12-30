# AccountingAgent

Agente contábil com loop próprio, ferramentas e aprovação humana. Recebe um documento
fiscal (JSON) e registra o lançamento contábil correto no plano de contas da empresa,
pedindo aprovação humana quando o valor passa do limite da política interna.

Projeto do Desafio do Ciclo 1 do curso **Engenharia de Agentes de IA em Produção (I2A2, turma piloto 2026.2)**.

## Por que isso é um agente, e não um prompt

Um prompt único devolve texto. Aqui o modelo **dirige o processo**: a cada volta ele
recebe o estado da conversa (incluindo o resultado das ferramentas) e decide sozinho
qual ferramenta chamar em seguida, até concluir ou até uma condição de parada disparar.

```
        ┌──────────────────────────── loop (max 12 voltas) ───────────────────────────┐
        │                                                                            │
  documento ──▶ PERCEBER ──▶ RACIOCINAR (LLM escolhe ferramenta) ──▶ AGIR (ferramenta)
                     ▲                                                      │
                     └──────────────── OBSERVAR (resultado entra no estado) ◀┘
                                                                             │
                              parada: finalizar() · limite · erros repetidos · erro de API
```

## Ferramentas

| Ferramenta | O que faz |
| --- | --- |
| `consultar_plano_de_contas(termo)` | Busca contas analíticas por nome ou código |
| `registrar_lancamento(data, conta_debito, conta_credito, valor, historico)` | Registra o lançamento; acima de R$ 10.000 fica `aguardando_aprovacao` |
| `aprovar_lancamento(lancamento_id, aprovador)` | Efetiva um lançamento pendente após aprovação humana |
| `consultar_saldo(conta)` | Saldo atual da conta |
| `finalizar(resumo)` | Encerra a tarefa — recusado se houver pendência sem decisão ou nenhum lançamento |

## Guardas de negócio (não dependem do modelo)

- Conta sintética não aceita lançamento (o agente recebe o erro e corrige).
- Débito e crédito precisam ser contas diferentes, valor > 0, data ISO válida.
- Acima de R$ 10.000,00 o lançamento **não é efetivado** sem aprovação humana explícita.
- `finalizar` é recusado se existir lançamento pendente ou nenhum lançamento efetivado.
- Limite de iterações e limite de erros repetidos impedem loop infinito.

## Como rodar

```bash
cp .env.example .env      # preencha LLM_API_KEY (qualquer endpoint compatível com OpenAI)
set -a; source .env; set +a

python3 -m accounting_agent.cli \
  --documento data/operacao_exemplo.json \
  --evidencia evidence/execucao.jsonl \
  --relatorio evidence/relatorio.json \
  --aprovacao-interativa
```

Saída: resumo do agente, lançamentos com status e o caminho da evidência.

## Evidência de execução

`evidence/execucao.jsonl` — um evento JSON por passo, com: `pensamento` (conteúdo e
chamadas escolhidas), `ferramenta` (argumentos, resultado e snapshot do estado),
`parada` (motivo) e `fim` (duração e resultado consolidado). É a prova de que o agente
rodou de verdade: dá para reconstruir cada decisão e cada lançamento.

## Testes

```bash
python3 tests/test_loop.py     # 5 testes, sem rede, com cérebro roteirizado
```

Cobrem: caminho feliz, gate de aprovação humana, guarda do `finalizar`, parada por
erros repetidos e rejeição de conta sintética.

## Estrutura

```
accounting_agent/
  loop.py     # o loop e as regras de parada
  brain.py    # cliente LLM (OpenAI-compatível) + cérebro roteirizado de teste
  tools.py    # ferramentas, schema e ambiente (estado do mundo)
  ledger.py   # plano de contas, lançamentos, saldos, validações
  trace.py    # trilha de evidência JSONL
  cli.py      # ponto de entrada
data/         # plano de contas e documento de exemplo
tests/        # testes de plumbing
evidence/     # trilhas geradas
```
